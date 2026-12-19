"""Model-facing source-reference choices resolve to immutable, validated citations."""
from enum import Enum
import json
from types import GenericAlias
from pydantic import Field,create_model
from ontoweave.semantic_models import (Model,MappingPlan,Concept,Mapping,Relation,EntityAssociation,
    SemanticRule,ProposedFinding,PlanException)
from ontoweave.discovery_validation import evidence_text,decimal_value,date_value


class SemanticWire:
    def __init__(self,context):
        self.context=context;self.choices={};self.catalog=[]
        def add(tag,quote,pointer):
            key='s'+str(len(self.choices)+1)
            self.choices[key]=dict(evidence=tag,quote=quote,pointer=pointer)
            self.catalog.append([key,tag,'quote' if quote is not None else 'pointer',quote if quote is not None else pointer])
        for tag,e in context.evidence.items():
            kind=e['evidence_type'];content=e['observed_content']
            if kind=='page':
                for line in dict.fromkeys(line.strip() for line in content['text'].splitlines() if line.strip()):add(tag,line,None)
            elif kind=='schema':
                for key in ('columns','foreign_keys','row_count'):
                    if key in content:add(tag,None,'/'+key)
            elif kind=='profile':add(tag,None,'/statistics')
            elif kind=='overlap':add(tag,None,'/shared_distinct')
            elif kind=='event_profile':
                for key in ('groups','timestamp_min','timestamp_max','invalid_timestamp_count'):
                    if key in content:add(tag,None,'/'+key)
            elif kind=='record':add(tag,evidence_text(content),None)
            elif isinstance(content,dict):
                for key in content:add(tag,None,'/'+key.replace('~','~0').replace('/','~1'))
        if not self.choices:raise ValueError('No actual source citations are available')
        choice=Enum('SourceReference',{k:k for k in self.choices},type=str)
        self.bindings={};self.binding_catalog=[]
        for asset,record in context.assets.items():
            seen=set()
            for tag,e in context.evidence.items():
                if e['asset_id']!=record['asset_id'] or e['evidence_type']!='schema':continue
                for index,column in enumerate(e['observed_content']['columns']):
                    if column['name'] in seen:continue
                    seen.add(column['name'])
                    key='b'+str(len(self.bindings)+1)
                    self.bindings[key]=dict(asset=asset,field=column['name'],discovery_candidate=None,
                        citations=[dict(evidence=tag,quote=None,pointer='/columns/'+str(index))])
                    values=[r['observed_content'][column['name']] for r in context.records.values()
                        if r.get('asset_id')==record['asset_id'] and r.get('evidence_type')=='record'
                        and r['observed_content'][column['name']] not in (None,'')]
                    transforms=['identity_v1']
                    for transform,parse in (('decimal_us_v1',decimal_value),('date_iso_v1',date_value)):
                        try:
                            if values:
                                for value in values:parse(str(value))
                                transforms.append(transform)
                        except ValueError:pass
                    self.binding_catalog.append([key,asset,column['name'],None,dict(examples=values[:2],supported_transforms=transforms)])
        for candidate,entry in context.candidates.items():
            if not entry['record_id'].startswith('SemanticCandidate:'):continue
            record=entry['record']
            definition=json.loads(record['definition'])
            tag=next(k for k,e in context.evidence.items() if e['evidence_id'] in record['evidence_ids'])
            key='b'+str(len(self.bindings)+1);asset=context.asset_alias[record['source_references'][0]]
            self.bindings[key]=dict(asset=asset,field=None,discovery_candidate=candidate,
                citations=[dict(evidence=tag,quote=definition['source_quote'],pointer=None)])
            self.binding_catalog.append([key,asset,None,candidate,dict(name=record['proposed_business_name'],
                value=definition['normalized_value'],type=definition['value_type'])])
        structured_keys=[k for k,v in self.bindings.items() if v['field'] is not None]
        document_keys=[k for k,v in self.bindings.items() if v['discovery_candidate'] is not None]
        binding_type=Enum('PhysicalSourceBinding',{k:k for k in structured_keys},type=str) if structured_keys else str
        document_type=Enum('NormalizedDocumentBinding',{k:k for k in document_keys},type=str) if document_keys else str
        rels=[k for k,e in context.candidates.items() if e['record_id'].startswith('RelationshipCandidate:')]
        rel_type=Enum('MeasuredRelationshipReference',{k:k for k in rels},type=str) if rels else str
        members=[k for k,e in context.evidence.items() if e['locator']['kind'] in ('sqlite_record','csv_row')]
        member_type=Enum('OriginalRecordReference',{k:k for k in members},type=str) if members else str
        fields={}
        for name,base,maximum,minimum in (
            ('concepts',Concept,20,1),('mappings',Mapping,100,1),('relations',Relation,30,0),
            ('entity_associations',EntityAssociation,20,0),('rules',SemanticRule,20,0),
            ('findings',ProposedFinding,10,0),('exceptions',PlanException,30,0)):
            overrides={'citations':(GenericAlias(list,choice),Field(min_length=1,max_length=5))}
            if base in (Relation,EntityAssociation):overrides['discovery_candidate']=(rel_type,...)
            if base is EntityAssociation:overrides['members']=(GenericAlias(list,member_type),Field(min_length=2,max_length=5))
            omitted={Concept:{'assets'},Mapping:{'asset','field','discovery_candidate','citations'},Relation:{'cardinality','citations'}}.get(base,set())
            definitions={key:(field.annotation,field) for key,field in base.model_fields.items() if key not in omitted}
            definitions.update({key:value for key,value in overrides.items() if key not in omitted})
            if base is Mapping:definitions['source_binding']=(binding_type,...)
            item=create_model('Proposed'+base.__name__,__base__=Model,**definitions)
            if base is Mapping and document_keys:
                document_definitions={k:v for k,v in definitions.items() if k not in ('transform','value_type')}
                document_definitions['source_binding']=(document_type,...)
                document_model=create_model('ProposedDocumentMapping',__base__=Model,**document_definitions)
                item=item | document_model if structured_keys else document_model
            fields[name]=(GenericAlias(list,item),Field(min_length=minimum,max_length=maximum))
        self.model=create_model('MappingPlan',__base__=MappingPlan,**fields)

    def tool_schema(self):
        # Preserve shared JSON Schema definitions rather than expanding the same
        # source-reference enum independently into every plan item type.
        return dict(type='function',function=dict(name='MappingPlan',description='Proposed declarative evidence-linked mapping plan; no approval.',
            parameters=self.model.model_json_schema(),strict=True))

    def payload(self):
        payload=dict(self.context.payload)
        payload.pop('document_attributes',None)
        payload['catalog']=[{k:v for k,v in entry.items() if k!='columns'} for entry in payload['catalog']]
        payload['mapping_bindings']=dict(columns=['binding','asset','field','document_candidate','observed_values_and_supported_transforms'],rows=self.binding_catalog)
        payload['source_references']=dict(columns=['reference','evidence','kind','verbatim_quote_or_pointer'],rows=self.catalog)
        # Page wording is present verbatim in the reference catalog; avoid duplicating it.
        payload['evidence']=[dict(e,content={'verbatim_lines_in_source_references':True}) if e['kind']=='page' else e for e in payload['evidence']]
        return payload

    def decode(self,raw):
        data=self.model.model_validate(raw).model_dump(mode='json')
        for name in ('concepts','mappings','relations','entity_associations','rules','findings','exceptions'):
            for item in data[name]:
                if name=='mappings':
                    item.update(self.bindings[item.pop('source_binding')])
                    if item['discovery_candidate']:
                        definition=json.loads(self.context.candidates[item['discovery_candidate']]['record']['definition'])
                        item.update(transform='identity_v1',value_type=definition['value_type'])
                elif name=='relations':
                    details=self.context.candidates[item['discovery_candidate']]['disposition']['details']
                    evidence_id=details['measurements'][0]['evidence_id']
                    tag=next(k for k,e in self.context.evidence.items() if e['evidence_id']==evidence_id)
                    item.update(cardinality=details['measured_cardinality'],citations=[dict(evidence=tag,quote=None,pointer='/shared_distinct')])
                else:item['citations']=[dict(self.choices[ref]) for ref in item['citations']]
        for concept in data['concepts']:
            sources=[self.context.asset_alias[self.context.evidence[c['evidence']]['asset_id']] for c in concept['citations']]
            sources.extend(m['asset'] for m in data['mappings'] if m['concept']==concept['key'])
            concept['assets']=list(dict.fromkeys(sources))
        return self.context.validate(MappingPlan.model_validate(data))

    def encode_for_test(self,plan):
        """Convert a synthetic test plan to the same constrained wire protocol."""
        data=plan.model_dump(mode='json')
        for name in ('concepts','mappings','relations','entity_associations','rules','findings','exceptions'):
            for item in data[name]:
                if name=='concepts':item.pop('assets')
                if name=='mappings':
                    item['source_binding']=next(k for k,v in self.bindings.items() if all(item[f]==v[f] for f in ('asset','field','discovery_candidate')))
                    if item['discovery_candidate']:
                        item.pop('transform');item.pop('value_type')
                    for key in ('asset','field','discovery_candidate','citations'):item.pop(key)
                    continue
                if name=='relations':
                    item.pop('cardinality');item.pop('citations');continue
                item['citations']=[next((k for k,v in self.choices.items() if v==citation),
                    next(k for k,v in self.choices.items() if v['evidence']==citation['evidence'])) for citation in item['citations']]
        return data
