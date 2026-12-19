"""A06 deterministic compilation from an exact persisted human-approved plan."""
import json
from collections import defaultdict,Counter
from pathlib import Path
from ontoweave.repository import connect
from ontoweave.workflow_store import WorkflowStore
from ontoweave.sources import stable_id
from ontoweave.semantic_agent import encoded
from ontoweave.discovery_validation import decimal_value,date_value

PUBLISHER_VERSION='stage4-v1'
EMBED_MODEL='text-embedding-3-small'
DIMENSIONS=1536
APP='OntoWeave AI'


def approved_input(root,thread,version=4):
    if version!=4:raise ValueError('Stage 4 is restricted to approved proposal Version 4')
    store=WorkflowStore(Path(root));packet=store.proposal(thread,version);info=store.thread(thread)
    with connect(store.repo.path) as db:
        row=db.execute('SELECT approval_id,content_hash,registry_refs FROM approved_plan_bindings WHERE thread_id=? AND version=?',(thread,version)).fetchone()
        if not row or row[1]!=packet['content_hash']:raise ValueError('Exact approved plan binding is missing')
        applied=db.execute('SELECT outcome FROM review_applications WHERE decision_id=?',(row[0],)).fetchone()
    decision=store.decision(row[0])
    if decision['action']!='approve' or decision['thread_id']!=thread or decision['version']!=version or decision['content_hash']!=packet['content_hash'] or applied!=('approved',):
        raise ValueError('Missing exact applied human approval')
    context=store.context(thread,packet);plan=context.validate(packet['plan'])
    if context.approval_blockers(plan):raise ValueError('Approved plan has unresolved validation blockers')
    refs=json.loads(row[2]);items=plan.concepts+plan.mappings+plan.relations+plan.rules+plan.entity_associations+plan.findings
    if set(refs)!={i.key for i in items}:raise ValueError('Registry bindings do not cover the approved plan exactly')
    fingerprints={r['source_location']:r['fingerprint'] for r in context.assets.values()}
    with connect(Path(root)/'runtime/registries.sqlite3') as db:
        for item in items:
            ref=refs[item.key]
            if ref['registry'] not in ('golden_entities','trusted_semantics','validated_findings'):raise ValueError('Unknown registry')
            record=db.execute('SELECT status,payload FROM '+ref['registry']+' WHERE stable_id=? AND version=?',(ref['stable_id'],ref['version'])).fetchone()
            if not record or record[0]!='approved':raise ValueError('A bound registry version is not valid approved knowledge')
            payload=json.loads(record[1])
            if payload['item']!=item.model_dump() or any(fingerprints.get(p)!=v for p,v in payload['fingerprints'].items()):
                raise ValueError('Registry content/fingerprint differs from the approved plan')
    return store,packet,info,decision,refs,context


def compile_publication(root,thread,*,revision=PUBLISHER_VERSION):
    store,packet,info,decision,refs,context=approved_input(root,thread)
    plan=packet['plan'];records=context.records
    if plan.entity_associations:raise ValueError('This publisher does not authorize inferred entity merging; use source record identities')
    version=stable_id('publication',decision['decision_id'],packet['content_hash'],info['snapshot_id'],revision,EMBED_MODEL,DIMENSIONS,'chars1000-overlap150-v1')
    nodes={};edges={};used_evidence=set();instances=defaultdict(list);chunks=[]
    def node(key,kind,**props):
        value=dict(id=key,kind=kind,props=dict(kind=kind,**props))
        if key in nodes and nodes[key]!=value:raise ValueError('Conflicting deterministic graph node')
        nodes[key]=value;return key
    def edge(kind,start,end,**props):
        key=stable_id('edge',kind,start,end,props)
        edges[key]=dict(id=key,start=start,end=end,props=dict(kind=kind,**props));return key
    def support(key,citations):
        for citation in citations:
            e=context.evidence[citation.evidence];used_evidence.add(e['evidence_id'])
            edge('SUPPORTED_BY',key,e['evidence_id'],pointer=citation.pointer or '',quote=citation.quote or '',evidence_status='observed')
    concept_ids={c.key:refs[c.key]['stable_id'] for c in plan.concepts}
    for c in plan.concepts:
        key=node(concept_ids[c.key],'Concept',plan_key=c.key,name=c.name,definition=c.definition,uncertainty=c.uncertainty,approved=True,registry_version=refs[c.key]['version'])
        support(key,c.citations)
    for group,kind in ((plan.mappings,'Attribute'),(plan.rules,'Rule'),(plan.findings,'Finding')):
        for item in group:
            key=node(refs[item.key]['stable_id'],kind,plan_key=item.key,definition_json=encoded(item.model_dump()),approved=True,registry_version=refs[item.key]['version'])
            support(key,item.citations)
            if kind=='Attribute':edge('HAS_ATTRIBUTE',concept_ids[item.concept],key)
    # Source records are actual immutable observations, not generated business fixtures.
    rows=defaultdict(dict)
    for eid,r in records.items():
        if r.get('evidence_type')!='record':continue
        locator=encoded(r['locator']);old=rows[r['asset_id']].get(locator)
        if old and old[1]!=r['observed_content']:raise ValueError('Contradictory source observations')
        if old is None or r['agent_id']=='A02':rows[r['asset_id']][locator]=(eid,r['observed_content'])
    for concept in plan.concepts:
        mappings=[m for m in plan.mappings if m.concept==concept.key]
        for alias in sorted({m.asset for m in mappings}):
            asset=context.assets[alias];aid=asset['asset_id'];selected=[m for m in mappings if m.asset==alias]
            physical=[m for m in selected if m.field is not None]
            if physical:
                if len(rows[aid])!=asset['record_count']:raise ValueError('Incomplete source record coverage')
                source_rows=list(rows[aid].values())
            else:
                source_rows=[(None,{})]
            for eid,raw in source_rows:
                values={};unknown=[];types={};mapping_ids=[];eids=[]
                for mapping in selected:
                    if mapping.field is not None:value=raw[mapping.field]
                    else:
                        candidate=context.candidates[mapping.discovery_candidate]['record']
                        definition=json.loads(candidate['definition']);value=definition['normalized_value'];eids.extend(candidate['evidence_ids'])
                    if value in (None,''):
                        value=None;unknown.append(mapping.property_name)
                    elif mapping.transform=='decimal_us_v1':value=format(decimal_value(str(value)),'f')
                    elif mapping.transform=='date_iso_v1':value=date_value(str(value))
                    if mapping.property_name in values and values[mapping.property_name]!=value:raise ValueError('Conflicting approved attribute assignments')
                    values[mapping.property_name]=value;types[mapping.property_name]=mapping.value_type;mapping_ids.append(refs[mapping.key]['stable_id'])
                locator=records[eid]['locator'] if eid else dict(kind='file',path=asset['source_location'])
                source_record=stable_id('source_record',asset['source_id'],asset['physical_name'],locator)
                key=stable_id('instance',concept_ids[concept.key],source_record)
                node(key,'Entity',concept_id=concept_ids[concept.key],concept_key=concept.key,source_id=asset['source_id'],asset_id=aid,source_record_id=source_record,
                    locator_json=encoded(locator),fingerprint=asset['fingerprint'],values_json=encoded(values),raw_values_json=encoded(raw),value_types_json=encoded(types),unknown_fields=unknown,
                    mapping_ids=mapping_ids,approved_mapping=True,identity_status='source_record_only',financial_grain='one_original_source_record')
                edge('INSTANCE_OF',key,concept_ids[concept.key]);edge('FROM_SOURCE',key,aid)
                if eid:eids.append(eid)
                for original in set(eids):used_evidence.add(original);edge('SUPPORTED_BY',key,original)
                instances[concept.key].append(dict(id=key,asset_id=aid,raw=raw,record_evidence_id=eid,source_record_id=source_record,locator=locator))
    relationship_metrics=[]
    for relation in plan.relations:
        ref=refs[relation.key]['stable_id'];entry=context.candidates[relation.discovery_candidate];candidate=entry['record'];details=entry['disposition']['details']
        proofs=details['measurements']
        if len(proofs)!=1:raise ValueError('Multiple relationship measurements require explicit reconciliation')
        observation=records[proofs[0]['evidence_id']]['observed_content']
        from_asset=candidate['from_reference'];to_asset=candidate['to_reference']
        left_asset=next(a['asset_id'] for a in context.assets.values() if a['physical_name']==observation['left'])
        if from_asset==left_asset:from_field,to_field=observation['left_column'],observation['right_column']
        else:from_field,to_field=observation['right_column'],observation['left_column']
        ls=[i for i in instances[relation.from_concept] if i['asset_id']==from_asset]
        rs=[i for i in instances[relation.to_concept] if i['asset_id']==to_asset]
        scope=observation.get('event_scope')
        if scope:
            if from_asset==left_asset:ls=[i for i in ls if str(i['raw'][scope['column']])==scope['value']]
            else:rs=[i for i in rs if str(i['raw'][scope['column']])==scope['value']]
        index=defaultdict(list)
        for i in rs:
            value=i['raw'][to_field]
            if value not in (None,''):index[str(value)].append(i)
        pairs=[];outdegree=Counter();indegree=Counter()
        for left in ls:
            value=left['raw'][from_field]
            if value in (None,''):continue
            for right in index.get(str(value),[]):
                pairs.append((left['id'],right['id']));outdegree[left['id']]+=1;indegree[right['id']]+=1
        if not pairs:raise ValueError('Approved relationship produced no actual source matches')
        maxout=max(outdegree.values(),default=0);maxin=max(indegree.values(),default=0)
        measured=('one' if maxin<=1 else 'many')+'-to-'+('one' if maxout<=1 else 'many')
        if measured!=relation.cardinality:raise ValueError('Publication cardinality differs from the approved proof')
        metric=dict(plan_key=relation.key,semantic_id=ref,cardinality=measured,event_scope=scope,from_rows=len(ls),to_rows=len(rs),edges=len(pairs),
            from_min=min((outdegree[i['id']] for i in ls),default=0),from_max=maxout,to_min=min((indegree[i['id']] for i in rs),default=0),to_max=maxin,
            unmatched_from=sum(i['id'] not in outdegree for i in ls),unmatched_to=sum(i['id'] not in indegree for i in rs))
        relationship_metrics.append(metric)
        node(ref,'Relationship',plan_key=relation.key,name=relation.name,from_concept=concept_ids[relation.from_concept],to_concept=concept_ids[relation.to_concept],cardinality=relation.cardinality,
            observed_scope_json=encoded(metric),approved=True,registry_version=refs[relation.key]['version']);support(ref,relation.citations)
        edge('SEMANTIC_RELATION',concept_ids[relation.from_concept],concept_ids[relation.to_concept],semantic_id=ref)
        for start,end in pairs:edge('INSTANCE_RELATION',start,end,semantic_id=ref,plan_key=relation.key,measurement_id=proofs[0]['evidence_id'],scope_json=encoded(scope))
    # Only pages explicitly cited by approved items are eligible for vector indexing.
    approved_pages=sorted(eid for eid in used_evidence if records[eid]['evidence_type']=='page')
    for eid in approved_pages:
        e=records[eid];text=e['observed_content']['text']
        if not text.strip():raise ValueError('Approved document evidence has no text')
        start=0
        while start<len(text):
            end=min(len(text),start+1000);chunk=text[start:end]
            key=stable_id('chunk',eid,start,end,chunk)
            node(key,'Chunk',evidence_id=eid,source_id=e['source_id'],asset_id=e['asset_id'],locator_json=encoded(e['locator']),page=e['locator']['page'],start=start,end=end,text=chunk,
                embedding_model=EMBED_MODEL,embedding_dimensions=DIMENSIONS,knowledge_status='observed_source_evidence')
            edge('CONTAINS_CHUNK',eid,key);chunks.append(dict(id=key,text=chunk,evidence_id=eid,page=e['locator']['page'],start=start,end=end))
            if end==len(text):break
            start=end-150
    history=store.review_packet(thread)
    exceptions=[dict(key=e.key,status='open',content=e.model_dump()) for e in plan.exceptions]
    exceptions.extend(dict(key=e['key'],status='quarantined',content=e['original'],reason=e['reason']) for e in history['quarantined_findings'])
    for exception in exceptions:
        key=stable_id('exception',exception)
        node(key,'Exception',status=exception['status'],approved=False,content_json=encoded(exception))
        for citation in exception['content']['citations']:
            # Historical exceptions remain review-only, never asserted as trusted semantics.
            if citation['evidence'] in context.evidence:
                eid=context.evidence[citation['evidence']]['evidence_id'];used_evidence.add(eid);edge('SUPPORTED_BY',key,eid,knowledge_status='unapproved_exception_history')
    for eid in sorted(used_evidence):
        e=records[eid]
        node(eid,'Evidence',source_id=e['source_id'],asset_id=e['asset_id'],locator_json=encoded(e['locator']),fingerprint=e['fingerprint'],
            evidence_type=e['evidence_type'],content_json=encoded(e['observed_content']),knowledge_status='observed',extraction_method=e['extraction_method'])
        edge('FROM_SOURCE',eid,e['asset_id'])
    needed_assets={n['props']['asset_id'] for n in nodes.values() if 'asset_id' in n['props']}
    for aid in needed_assets:
        a=records[aid];node(aid,'Asset',source_id=a['source_id'],physical_name=a['physical_name'],path=a['source_location'],fingerprint=a['fingerprint'])
    for link in edges.values():
        if link['start'] not in nodes or link['end'] not in nodes:raise ValueError('Dangling compiled graph relationship')
    ontology=dict(format='OntoWeave JSON Ontology 1',publisher_revision=revision,version=version,thread_id=thread,proposal_version=4,proposal_hash=packet['content_hash'],
        approval=decision,snapshot_id=info['snapshot_id'],run_id=info['run_id'],registry_bindings=refs,concepts=[c.model_dump() for c in plan.concepts],attributes=[m.model_dump() for m in plan.mappings],
        relationships=[r.model_dump() for r in plan.relations],rules=[r.model_dump() for r in plan.rules],findings=[f.model_dump() for f in plan.findings],
        exceptions=exceptions,limitations=plan.limitations,provenance=context.manifest(),relationship_metrics=relationship_metrics,
        instance_grain='Original source record per approved concept/asset; no inferred account or patient merging',
        financial_policy=dict(decimal_representation='exact_decimal_strings',unknown='null_with_unknown_fields',aggregation='per_source_record_before_child_join',cross_source_payments='reports_not_receipts'),
        document_link_status='Deferred: no document-to-claim or document-to-patient joins are authorized',embedding=dict(model=EMBED_MODEL,dimensions=DIMENSIONS,chunking='page-bound chars1000 overlap150'))
    material=dict(ontology=ontology,nodes=sorted(nodes.values(),key=lambda n:n['id']),edges=sorted(edges.values(),key=lambda e:e['id']),chunks=chunks)
    material['content_hash']=stable_id('compiled_content',material)
    return material


def document_link_contract(root,thread,target_concept):
    """A separately reviewed draft, with no authority in the publisher."""
    store,packet,info,decision,refs,context=approved_input(root,thread)
    if target_concept not in {c.key for c in packet['plan'].concepts}:raise ValueError('Select an approved target concept')
    document_mappings=[m for m in packet['plan'].mappings if m.discovery_candidate]
    # Roles are selected by actual validated attribute value overlap, never filenames.
    proposals=[]
    for mapping in document_mappings:
        candidate=context.candidates[mapping.discovery_candidate]['record'];definition=json.loads(candidate['definition'])
        if definition['value_type']!='text':continue
        value=definition['normalized_value']
        if not isinstance(value,str):continue
        for target in packet['plan'].mappings:
            if target.concept!=target_concept or target.field is None or target.asset==mapping.asset:continue
            aid=context.assets[target.asset]['asset_id'];observations={encoded(r['locator']):r for r in context.records.values() if r.get('asset_id')==aid and r.get('evidence_type')=='record' and r.get('agent_id')=='A02'}
            matches=[r for r in observations.values() if str(r['observed_content'][target.field])==value]
            values=[r['observed_content'][target.field] for r in observations.values()]
            if len(matches)==1 and len(set(map(str,values)))==len(values) and all(v not in (None,'') for v in values):
                proposals.append(dict(document_mapping=mapping.key,document_candidate_id=candidate['candidate_id'],page_evidence_ids=candidate['evidence_ids'],
                    target_mapping=target.key,target_asset_id=aid,target_field=target.field,target_evidence_ids=[r['evidence_id'] for r in matches],
                    comparison='exact_validated_text_value',observed_value=value,observed_match_count=1,target_observed_rows=len(observations),identity_merge=False,
                    document_asset_id=context.assets[mapping.asset]['asset_id'],document_fingerprint=context.assets[mapping.asset]['fingerprint'],
                    page_locators=[context.records[e]['locator'] for e in candidate['evidence_ids']],
                    target_fingerprint=context.assets[target.asset]['fingerprint'],target_locators=[r['locator'] for r in matches]))
    contract=dict(format='OntoWeave Deferred Document Link Draft 1',status='review_required_not_authorized',target_concept=target_concept,based_on_proposal_version=4,proposal_hash=packet['content_hash'],
        snapshot_id=info['snapshot_id'],approval_id=None,approval_required=True,execution_enabled=False,candidates=proposals,
        join_policy=dict(source='validated_document_attribute.normalized_value',comparison='exact_text',on_missing='quarantine',on_multiple='quarantine',
            per_document_target='zero_or_one',per_target_documents='zero_or_many',document_identity='source_namespace_fingerprint_page_attribute',
            materialization='association_only_no_patient_merge',financial_semantics='reported_determination_not_cash_receipt',
            repeat_reports='retain_versions_and_conflicts_never_add_as_independent_payments'),
        requirements=['Explicit human approval of this exact contract version/hash before executable join support is enabled',
            'No filename matching; keep document/page/attribute normalization and target key evidence',
            'Missing or duplicate target matches are quarantined, not guessed',
            'Multiple reports/versions for one claim remain separate; no double-counted payments or patient merges',
            'Observed matching does not establish future mandatory cardinality or actual receipt',
            'Revalidate source fingerprints, optionality and conflict history before publication'])
    contract['contract_hash']=stable_id('document_link_contract',contract)
    return contract
