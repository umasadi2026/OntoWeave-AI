"""Bounded original-page observations and source-qualified comparison context.

Observed page labels are NOT ontology attributes or trusted-registry additions.
Only evidence already published under the approved snapshot is reachable here.
"""
import json
import re
from collections import defaultdict,deque

MAX_PAGES=50
MAX_TEXT=500_000
MAX_CONTEXT_PATHS=1000


def labeled_spans(text):
    matches=list(re.finditer(r'(?m)(?:^|[ \t]{2,})([A-Za-z][A-Za-z _/-]{0,70}):[ \t]*',text))
    spans=defaultdict(list)
    for index,match in enumerate(matches):
        end=text.find('\n',match.end())
        if end<0:end=len(text)
        if index+1<len(matches) and matches[index+1].start()<end:end=matches[index+1].start()
        quote=text[match.start(1):end].rstrip();value=text[match.end():end].strip()
        if not quote:continue
        name=' '.join(match.group(1).split())
        spans[name].append(dict(label=name,value=value,quote=quote,start=match.start(1),end=match.start(1)+len(quote)))
    return dict(spans)


def published_document_catalog(knowledge):
    evidence=knowledge.nodes;by_path=defaultdict(list)
    for eid,node in evidence.items():
        if node['kind']!='Evidence':continue
        locator=json.loads(node['props']['locator_json'])
        if locator.get('kind')=='pdf_page':by_path[locator['path']].append((eid,locator,json.loads(node['props']['content_json'])))
    concepts={};paths=defaultdict(set)
    for node in evidence.values():
        if node['kind']!='Entity':continue
        props=node['props'];locator=json.loads(props['locator_json'])
        if locator.get('path') not in by_path:continue
        key=props['concept_key'];paths[key].add(locator['path'])
        entry=concepts.setdefault(key,dict(labels={'@text'},source_ids=set(),document_count=0,page_count=0,examples=defaultdict(set),status='observed published page labels; @text is the verbatim-page channel, never a registered semantic attribute'))
        entry['source_ids'].add(props['source_id'])
    for key,files in paths.items():
        entry=concepts[key];entry['document_count']=len(files)
        for path in sorted(files):
            for _,_,content in by_path[path]:
                entry['page_count']+=1
                for label,items in labeled_spans(content['text']).items():
                    entry['labels'].add(label);entry['examples'][label].update(item['value'] for item in items)
        if len(entry['labels'])>128:raise ValueError('Observed document label inventory exceeds bound')
        entry['labels']=sorted(entry['labels']);entry['source_ids']=sorted(entry['source_ids'])
        entry['examples']={label:sorted(values)[:3] for label,values in sorted(entry['examples'].items())}
    return concepts


def _page_selection(knowledge,result,doc):
    entities=result['selections'].get(doc.concept,[])
    allowed={n['id'] for n in entities};paths={json.loads(n['props']['locator_json'])['path'] for n in entities}
    supported={e['end'] for e in knowledge.material['edges'] if e['start'] in allowed and e['props']['kind']=='SUPPORTED_BY'}
    pages={};by_path=defaultdict(set);counts=defaultdict(set)
    for eid,node in knowledge.nodes.items():
        if node['kind']!='Evidence':continue
        locator=json.loads(node['props']['locator_json'])
        if locator.get('kind')!='pdf_page' or locator.get('path') not in paths:continue
        content=json.loads(node['props']['content_json']);count=content.get('page_count')
        if type(count)is int and count>0:counts[locator['path']].add(count)
        if eid in supported:
            pages[eid]=dict(locator=locator,content=content);by_path[locator['path']].add(locator['page'])
    missing=[]
    for path in sorted(paths):
        if len(counts[path])!=1:missing.append(dict(path=path,reason='unknown or contradictory published page count'));continue
        expected=set(range(1,next(iter(counts[path]))+1))
        if by_path[path]!=expected:missing.append(dict(path=path,reason='not every original page has authorized published evidence',missing_pages=sorted(expected-by_path[path])))
    return entities,pages,missing


def read_document_observations(knowledge,plan,result):
    """Read the original text already attached to approved document entities."""
    from ontoweave.qa_retrieval import citation,matches
    doc=plan.document;entities,pages,missing=_page_selection(knowledge,result,doc)
    if doc.coverage=='complete' and missing:raise ValueError('Complete document coverage unavailable: '+json.dumps(missing))
    if len(pages)>MAX_PAGES or sum(len(p['content']['text']) for p in pages.values())>MAX_TEXT:raise ValueError('Document evidence bound exceeded; narrow the scope rather than claim exhaustive coverage')
    expected_ids=set(pages)
    if doc.coverage=='relevant':
        ranked={hit['evidence_id'] for hit in result['documents']};pages={eid:p for eid,p in pages.items() if eid in ranked}
    rows=[];criteria_missing=[];missing_fields=[];ambiguous_bindings=[]
    fake_catalog=dict(concepts={'page':dict(properties={label:dict(type='text') for label in knowledge.catalog['document_evidence'][doc.concept]['labels']})})
    criteria=doc.filters+[f for g in doc.filter_groups for f in g.filters]
    labels=set(doc.fields)|{f.property for f in criteria}
    for eid,page in sorted(pages.items(),key=lambda p:(p[1]['locator']['path'],p[1]['locator']['page'])):
        text=page['content']['text'];spans=labeled_spans(text)
        spans['@text']=[dict(label='@text',value=text,quote=text,start=0,end=len(text))]
        # Text predicates over repeated labels use any observed value. Missing
        # values are false except explicit is_missing, never fabricated negatives.
        def test(f):
            values=[s['value'] for s in spans.get(f.property,[])]
            if f.operator=='is_missing':return not any(v.strip() for v in values)
            if not any(v.strip() for v in values):return False
            return any(matches(dict(props=dict(concept_key='page',values_json=json.dumps({f.property:v}))),[f],fake_catalog) for v in values if v.strip())
        for f in criteria:
            if f.operator!='is_missing' and not any(s['value'].strip() for s in spans.get(f.property,[])):criteria_missing.append(dict(evidence_id=eid,label=f.property))
        good=all(test(f) for f in doc.filters) and all((all if g.junction=='all' else any)(test(f) for f in g.filters) for g in doc.filter_groups)
        if not good:continue
        result['citations'][eid]=citation(knowledge,eid)
        values={};quotes={}
        mixed_conditions={f.property for f in criteria if len({s['value'] for s in spans.get(f.property,[])})>1}
        for label in list(dict.fromkeys(doc.fields+sorted(labels-set(doc.fields)))):
            observations=spans.get(label,[])
            if label in doc.fields:
                values[label]=None if not any(s['value'].strip() for s in observations) else observations[0]['value'] if len(observations)==1 else [s['value'] for s in observations]
                if mixed_conditions and label not in mixed_conditions:
                    # Multiple outcomes/subjects on one page do not authorize
                    # pairing different labels by position or invented line grain.
                    values[label]=None;ambiguous_bindings.append(dict(evidence_id=eid,label=label,condition_labels=sorted(mixed_conditions)))
                if values[label] is None:missing_fields.append(dict(evidence_id=eid,label=label))
            quotes[label]=observations
        rows.append(dict(concept=doc.concept,evidence_id=eid,locator=page['locator'],values=values,quotes=quotes,status='verbatim source observations; not new trusted semantic attributes'))
    coverage=dict(mode=doc.coverage,documents_expected=len({json.loads(n['props']['locator_json'])['path'] for n in entities}),pages_expected=len(expected_ids),pages_scanned=len(pages),scanned_evidence_ids=sorted(pages),matched_pages=len(rows),missing_pages=missing,criteria_missing=criteria_missing,missing_fields=missing_fields,ambiguous_bindings=ambiguous_bindings,
        complete=doc.coverage=='complete' and not missing and set(pages)==expected_ids and not criteria_missing and not missing_fields and not ambiguous_bindings)
    return rows,coverage


def related_source_differences(knowledge,plan,result,statements):
    """Keep distinct related reports; lexical label overlap is NOT field equivalence."""
    if not statements or (plan.request and not plan.request.allow_related_context):return []
    from ontoweave.qa_retrieval import citation
    edges=knowledge.material['edges'];nodes=knowledge.nodes
    roles={r['semantic_id'] for r in knowledge.catalog['relations'].values()}
    adjacency=defaultdict(list);proof=defaultdict(list)
    for e in edges:
        if e['props']['kind']=='SUPPORTED_BY':proof[e['start']].append(e['end'])
        if e['props']['kind'] in ('INSTANCE_RELATION','DOCUMENT_CLAIM_ASSOCIATION') and e['props'].get('semantic_id') in roles:
            adjacency[e['start']].append((e['end'],e['id']));adjacency[e['end']].append((e['start'],e['id']))
    by_path=defaultdict(list)
    for n in result['selections'].get(plan.document.concept,[]):by_path[json.loads(n['props']['locator_json'])['path']].append(n['id'])
    generic={'reported','text','value','source','document','description','code'}
    tokens=lambda key:set(re.findall(r'[a-z]+',key.casefold()))-generic
    differences=[];visited_paths=0
    for statement in statements:
        for root in by_path[statement['locator']['path']]:
            queue=deque([(root,[])]);seen={root}
            while queue:
                node_id,path=queue.popleft()
                if len(path)==2:continue
                for target,edge in adjacency[node_id]:
                    if target in seen:continue
                    seen.add(target);new_path=path+[edge];visited_paths+=1
                    if visited_paths>MAX_CONTEXT_PATHS:raise ValueError('Related report comparison exceeds bounded scope')
                    queue.append((target,new_path));node=nodes.get(target)
                    if not node or node['kind']!='Entity' or node['props']['concept_key']==plan.document.concept:continue
                    props=node['props'];concept=props['concept_key'];values=json.loads(props['values_json'])
                    for label,primary in statement['values'].items():
                        if primary is None:continue
                        for field,value in values.items():
                            if value is None or knowledge.catalog['concepts'][concept]['properties'].get(field,{}).get('type')!='text' or not tokens(label)&tokens(field):continue
                            if isinstance(primary,list) and str(value) in primary:continue
                            if str(primary).casefold().strip()==str(value).casefold().strip():continue
                            eids=proof[target]
                            if not eids:raise ValueError('Related source observation has no original evidence')
                            for eid in eids:result['citations'][eid]=citation(knowledge,eid)
                            differences.append(dict(document_evidence_id=statement['evidence_id'],document_label=label,document_value=primary,context_concept=concept,context_property=field,context_value=value,context_entity_id=target,context_evidence_ids=eids,path_edge_ids=new_path,
                                status='potential source difference; lexical field affinity is not approved semantic equivalence; neither report overrides the other',answer_role='context_only'))
    return differences


def verify_document_observations(answer,knowledge,plan,result):
    for item in answer.get('document_statements',[]):
        node=knowledge.nodes[item['evidence_id']];text=json.loads(node['props']['content_json'])['text']
        for observations in item['quotes'].values():
            for obs in observations:
                if text[obs['start']:obs['end']]!=obs['quote']:raise ValueError('Document quote offsets do not match original evidence')
        if any(key not in plan.document.fields for key in item['values']):raise ValueError('Document answer introduced an unrequested field')
    if plan.document:
        replay=dict(result);replay['citations']=dict(result['citations'])
        rows,coverage=read_document_observations(knowledge,plan,replay)
        if rows!=answer.get('document_statements') or coverage!=answer.get('document_coverage'):raise ValueError('Document answer relevance or scoped completeness verification failed')
        differences=related_source_differences(knowledge,plan,replay,rows)
        if differences!=answer.get('source_differences'):raise ValueError('Related source differences were dropped or substituted')
