"""A07 active-only, allowlisted Neo4j reads and source-record-grain calculations."""
import json
import re
import sqlite3
from collections import defaultdict,deque
from contextlib import contextmanager
from decimal import Decimal, InvalidOperation
from datetime import date, datetime
from pathlib import Path
from neo4j import Query, READ_ACCESS
from ontoweave.publication_graph import GraphPublisher
from ontoweave.publication_plan import EMBED_MODEL, DIMENSIONS
from ontoweave.publication_embeddings import EmbeddingBudget
from ontoweave.sources import stable_id, fingerprint
from ontoweave.qa_models import validate_plan

MAX_ENTITIES = 1000
MAX_EDGES = 4000
MAX_CONNECTION_PATHS = 10000


@contextmanager
def readonly(path):
    db = sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True)
    try:
        db.execute('PRAGMA query_only=ON')
        yield db
    finally:db.close()


class ReadGraph:
    """Only fixed query templates are reachable through this service interface."""
    QUERIES = {
        'active': 'MATCH (c:OWControl {name:$app}) RETURN c.active_version AS version,c.content_hash AS hash',
        'nodes': 'MATCH (n:OWNode {app:$app,version:$version}) RETURN n.id AS id,properties(n) AS props LIMIT $limit',
        'edges': 'MATCH (a)-[r:OW_LINK {app:$app,version:$version}]->(b) RETURN r.id AS id,a.id AS start,b.id AS end,a.app AS start_app,b.app AS end_app,a.version AS start_version,b.version AS end_version,properties(r) AS props LIMIT $limit',
        'entities': 'MATCH (n:OWNode {app:$app,version:$version,kind:"Entity",concept_key:$concept}) RETURN n.id AS id,properties(n) AS props ORDER BY n.id LIMIT $limit',
        'entity_ids': 'MATCH (n:OWNode {app:$app,version:$version,kind:"Entity"}) WHERE n.id IN $ids RETURN n.id AS id,properties(n) AS props ORDER BY n.id LIMIT $limit',
        'links': 'MATCH (a:OWNode {app:$app,version:$version})-[r:OW_LINK {app:$app,version:$version}]->(b:OWNode {app:$app,version:$version}) WHERE r.semantic_id=$semantic AND r.kind IN ["INSTANCE_RELATION","DOCUMENT_CLAIM_ASSOCIATION"] AND (a.id IN $ids OR b.id IN $ids) RETURN r.id AS id,a.id AS start,b.id AS end,properties(r) AS props ORDER BY r.id LIMIT $limit',
        'evidence': 'MATCH (a:OWNode {app:$app,version:$version})-[r:OW_LINK {app:$app,version:$version,kind:"SUPPORTED_BY"}]->(e:OWNode {app:$app,version:$version,kind:"Evidence"}) WHERE a.id IN $ids RETURN a.id AS entity,e.id AS evidence,properties(e) AS props ORDER BY a.id,e.id LIMIT $limit',
        'vector': 'CALL db.index.vector.queryNodes($index,$k,$vector) YIELD node,score WHERE node.app=$app AND node.version=$version RETURN node.id AS id,node.evidence_id AS evidence_id,node.locator_json AS locator_json,node.text AS text,node.start AS start,node.end AS end,score ORDER BY score DESC',
    }
    def __init__(self, root):
        self.connection = GraphPublisher(Path(root)); self.app = self.connection.app
    def close(self):self.connection.close()
    def run(self, operation, **params):
        query = self.QUERIES[operation]
        with self.connection.driver.session(database=self.connection.database, default_access_mode=READ_ACCESS) as session:
            return session.run(Query(query, timeout=15), app=self.app, **params).data()
    def active(self):
        rows = self.run('active')
        if len(rows) != 1 or not rows[0]['version']:raise ValueError('No active approved graph')
        return rows[0]
    def vector(self, version, vector, k=5):
        if not 1 <= k <= 10:raise ValueError('Vector top-k must be 1..10')
        if self.active()['version'] != version:raise ValueError('Active version changed')
        index, _ = self.connection.identity(version)
        return self.run('vector',version=version,index=index,k=k,vector=EmbeddingBudget.validate(vector))


class ActiveKnowledge:
    def __init__(self, root, graph):
        self.root = Path(root).resolve(); self.graph = graph
        active = graph.active(); self.version = active['version']
        if not re.fullmatch(r'publication:[0-9a-f]{64}',self.version):raise ValueError('Invalid active version')
        self.material = json.loads((self.root/'runtime/publications'/(self.version.split(':')[1]+'.json')).read_text(encoding='utf-8'))
        body = dict(self.material); digest = body.pop('content_hash')
        if stable_id('compiled_content',body) != digest or active['hash'] != digest or body['ontology']['version'] != self.version:
            raise ValueError('Active graph is not bound to its immutable approved artifact')
        if len(body['nodes']) > 2500 or len(body['edges']) > 6000:raise ValueError('Active graph exceeds bounded POC verification capacity')
        self.ontology = body['ontology']; self.nodes = {n['id']:n for n in body['nodes']}
        self.validate_authority()
        vectors = {}
        with readonly(self.root/'runtime/stage4_usage.sqlite3') as db:
            for chunk in body['chunks']:
                row = db.execute('SELECT vector FROM embedding_cache WHERE cache_key=? AND model=? AND dimensions=?',
                    (stable_id('embedding',EMBED_MODEL,DIMENSIONS,chunk['text']),EMBED_MODEL,DIMENSIONS)).fetchone()
                if not row:raise ValueError('Published evidence embedding cache is missing')
                vectors[chunk['id']] = EmbeddingBudget.validate(json.loads(row[0]))
        # Exact live graph verification detects tampering, duplicate IDs and cross-version endpoints.
        expected_nodes, expected_edges, _ = graph.connection.payloads(self.material,vectors)
        rows = graph.run('nodes',version=self.version,limit=2501)
        edges = graph.run('edges',version=self.version,limit=6001)
        if len(rows)!=len(expected_nodes) or {n['id']:n['props'] for n in rows}!={n['id']:n['props'] for n in expected_nodes}:
            raise ValueError('Active graph node integrity failure')
        if any((e['start_app'],e['end_app'],e['start_version'],e['end_version'])!=(graph.app,graph.app,self.version,self.version) for e in edges):
            raise ValueError('Cross-version/app graph edge')
        if len(edges)!=len(expected_edges) or {e['id']:(e['start'],e['end'],e['props']) for e in edges}!={e['id']:(e['start'],e['end'],e['props']) for e in expected_edges}:
            raise ValueError('Active graph relationship integrity failure')
        self.catalog = self.make_catalog()

    def validate_authority(self):
        o = self.ontology
        with readonly(self.root/'runtime/metadata.sqlite3') as db:
            d=db.execute('SELECT thread_id,version,content_hash,action FROM human_decisions WHERE decision_id=?',(o['approval']['decision_id'],)).fetchone()
            applied=db.execute('SELECT outcome FROM review_applications WHERE decision_id=?',(o['approval']['decision_id'],)).fetchone()
            binding=db.execute('SELECT approval_id,content_hash,registry_refs FROM approved_plan_bindings WHERE thread_id=? AND version=?',(o['thread_id'],o['proposal_version'])).fetchone()
        if d!=(o['thread_id'],o['proposal_version'],o['proposal_hash'],'approve') or applied!=('approved',) or not binding or binding[:2]!=(o['approval']['decision_id'],o['proposal_hash']) or json.loads(binding[2])!=o['registry_bindings']:
            raise ValueError('Active ontology lacks exact applied human approval/registry bindings')
        approved_items={i['key']:i for group in ('concepts','attributes','relationships','rules','findings') for i in o[group] if i['key'] in o['registry_bindings']}
        with readonly(self.root/'runtime/registries.sqlite3') as db:
            for key, ref in o['registry_bindings'].items():
                if ref['registry'] not in ('golden_entities','trusted_semantics','validated_findings'):raise ValueError('Unknown registry')
                row=db.execute('SELECT status,payload FROM '+ref['registry']+' WHERE stable_id=? AND version=?',(ref['stable_id'],ref['version'])).fetchone()
                if not row or row[0]!='approved' or json.loads(row[1])['item']!=approved_items.get(key):raise ValueError('Approved registry record changed or invalidated')
        for n in self.nodes.values():
            if n['kind']!='Asset':continue
            p=n['props'];path=(self.root/p['path']).resolve()
            if not path.is_relative_to(self.root/'data/sources') or fingerprint(path)!=p['fingerprint']:raise ValueError('Source snapshot changed; review required')
        if o.get('document_link_contract'):
            from ontoweave.document_links import verify_decision
            approval=o['document_link_approval'];verify_decision(self.root,approval)
            contract=dict(o['document_link_contract']);h=contract.pop('contract_hash')
            if stable_id('eob_claim_execution_contract',contract)!=h or approval['contract_hash']!=h:raise ValueError('Document contract approval mismatch')
            receipt=json.loads((self.root/'runtime/document_link_execution_receipt.json').read_text(encoding='utf-8'))
            verify_decision(self.root,receipt['authorization'])
            if receipt['manifest']['version']!=self.version or receipt['manifest']['content_hash']!=self.material['content_hash'] or receipt['authorization']['manifest_hash']!=receipt['manifest']['manifest_hash'] or receipt['authorization']['action']!='execute':raise ValueError('Document-link activation authorization mismatch')

    def make_catalog(self):
        o=self.ontology;concepts={c['key']:dict(name=c['name'],definition=c['definition'],properties={}) for c in o['concepts']}
        for a in o['attributes']:
            concepts[a['concept']]['properties'][a['property_name']]=dict(type=a['value_type'],mapping=a['key'])
        refs=o['registry_bindings'];relations={}
        for r in o['relationships']:
            if r['key'] in refs:
                sid=refs[r['key']]['stable_id'];definition=self.nodes[sid]['props']
                relations[r['key']]=dict(name=r['name'],semantic_id=sid,from_concept=r['from_concept'],to_concept=r['to_concept'],cardinality=r['cardinality'],scope=json.loads(definition['observed_scope_json']))
            else:
                candidates=o.get('document_link_contract',{}).get('candidates',[])
                from_ids={c['document_concept_id'] for c in candidates};to_ids={c['claim_concept_id'] for c in candidates}
                names={v['stable_id']:k for k,v in refs.items() if k in concepts}
                if len(from_ids)!=1 or len(to_ids)!=1 or r['key'] not in self.nodes:raise ValueError('Unknown approved relationship extension')
                relations[r['key']]=dict(name=r['name'],semantic_id=r['key'],from_concept=names[next(iter(from_ids))],to_concept=names[next(iter(to_ids))],cardinality=o['document_link_contract']['cardinality'])
        # Small observed value samples aid interpretation; they never establish new semantics.
        for key,concept in concepts.items():
            rows=[n['props'] for n in self.nodes.values() if n['kind']=='Entity' and n['props']['concept_key']==key]
            concept['observed_rows']=len(rows)
            for name,property in concept['properties'].items():
                values=[json.loads(n['values_json']).get(name) for n in rows]
                distinct=sorted({str(v) for v in values if v is not None})
                property.update(observed_examples=distinct[:6],distinct=len(distinct),unknown=sum(v is None for v in values))
        rules=[dict(r,registry_status='approved',human_approval=o['approval']['decision_id']) for r in o['rules']]
        from ontoweave.qa_documents import published_document_catalog
        return dict(concepts=concepts,relations=relations,rules=rules,document_evidence=published_document_catalog(self),source_ids=sorted({n['props']['source_id'] for n in self.nodes.values() if n['kind']=='Asset'}),limitations=o['limitations'],exceptions=o['exceptions'],financial_policy=o['financial_policy'],graph_version=self.version,source_snapshot_id=o['snapshot_id'],default_scope='Current approved source snapshot; no date range is required unless the question calls for temporal filtering.')


def decimal(value):
    try:result=Decimal(str(value))
    except InvalidOperation:raise ValueError('Invalid decimal source value') from None
    if not result.is_finite():raise ValueError('Nonfinite financial value')
    return result


def matches(node, filters, catalog, groups=()):
    """Literal, bounded CNF predicates evaluated on parameter-selected source rows.

    Legacy filters are AND. Each explicit ALL/ANY group is ANDed with them.
    Null is false for every comparison except is_missing. Equality retains its
    legacy case-sensitive default; contains/starts_with default to Unicode
    casefold. Explicit case_sensitive overrides either. No SQL/regex is emitted.
    """
    values=json.loads(node['props']['values_json']);concept=node['props']['concept_key']
    def test(f):
        value=values.get(f.property)
        if f.operator=='is_missing':return value is None
        if value is None:return False
        other=f.value
        if f.operator.startswith('date_'):
            value,other=observed_date(value),observed_date(other)
            return {'date_eq':lambda:value==other,'date_gte':lambda:value>=other,'date_lte':lambda:value<=other}[f.operator]()
        if catalog['concepts'][concept]['properties'][f.property]['type']=='decimal':value,other=decimal(value),decimal(other)
        elif isinstance(value,str) and isinstance(other,str):
            case=f.case_sensitive if f.case_sensitive is not None else f.operator not in ('contains','starts_with')
            if not case:value,other=value.casefold(),other.casefold()
        return {'eq':lambda:value==other,'ne':lambda:value!=other,'contains':lambda:str(other) in str(value),
                'starts_with':lambda:str(value).startswith(str(other)),'gte':lambda:value>=other,'lte':lambda:value<=other}[f.operator]()
    return all(test(f) for f in filters) and all((all if group.junction=='all' else any)(test(f) for f in group.filters) for group in groups)


def observed_date(value):
    """Only unambiguous ISO/compact ISO dates/timestamps; no inferred locale or source rewrite."""
    text=str(value)
    try:return date.fromisoformat(text).isoformat()
    except ValueError:
        try:return datetime.fromisoformat(text).date().isoformat()
        except ValueError:raise ValueError('Date predicate needs unambiguous ISO source values; clarify the scope') from None


def calculate(nodes, measure):
    unique={n['id']:n for n in nodes}
    # Deduplicate paths, never distinct people by account/name/amount.
    source_keys=[n['props']['source_record_id'] for n in unique.values()]
    if len(set(source_keys))!=len(source_keys):raise ValueError('Multiple graph entities represent the same calculation grain')
    groups=defaultdict(list)
    for n in unique.values():groups[json.loads(n['props']['values_json']).get(measure.group_by) if measure.group_by else None].append(n)
    if not groups:groups[None]=[]
    results=[]
    for key,records in sorted(groups.items(),key=lambda p:str(p[0])):
        values=[json.loads(n['props']['values_json']).get(measure.property) for n in records] if measure.property else []
        known=[v for v in values if v is not None];unknown=len(values)-len(known)
        if measure.operation=='count':result=len(records)
        elif measure.operation=='count_distinct':result=len(set(known))
        elif not known:result=None
        else:
            nums=[decimal(v) for v in known]
            result={'sum':lambda:sum(nums,Decimal(0)),'mean':lambda:sum(nums,Decimal(0))/len(nums),'min':lambda:min(nums),'max':lambda:max(nums)}[measure.operation]()
        results.append(dict(concept=measure.concept,operation=measure.operation,property=measure.property,group_by=measure.group_by,group=key,value=None if result is None else str(result),rows=len(records),known_values=len(known),unknown_values=unknown,qualification='known values only; incomplete total' if unknown else 'observed source-record scope',grain='one original source record per approved concept',entity_ids=sorted(n['id'] for n in records)))
    return results


def connection_groups(knowledge,plan,result):
    """Join only actual approved edges along acyclic concept routes, retaining witnesses.

    Connection rows are explanatory evidence, NEVER the input grain of financial
    aggregates. Matching values, account numbers or unrelated audit events do not
    create a path. Fail closed when complete path enumeration exceeds the bound.
    """
    catalog=knowledge.catalog;selected=result['selections'];adjacency=defaultdict(list)
    by_id={n['id']:n for rows in selected.values() for n in rows}
    for step in plan.traversals:
        adjacency[step.from_concept].append((step.to_concept,step))
        adjacency[step.to_concept].append((step.from_concept,step))
    indexed=defaultdict(lambda:defaultdict(list))
    for edge in result['paths']:
        if edge['start'] in by_id and edge['end'] in by_id:
            indexed[edge['props']['semantic_id']][edge['start']].append((edge['end'],edge['id']))
            indexed[edge['props']['semantic_id']][edge['end']].append((edge['start'],edge['id']))
    roots=(plan.connection_concepts[:1] if plan.intent=='connections' else [])+([plan.root_concept] if plan.root_concept else [])+[s.concept for s in plan.additional_scopes]
    visited=set();groups=[]
    projections={d.concept:d.properties for d in plan.display_properties}
    def preview(node_id):
        n=by_id[node_id];concept=n['props']['concept_key'];values=json.loads(n['props']['values_json'])
        names=projections.get(concept) or list(values)[:3]
        return dict(entity_id=node_id,concept=concept,concept_name=catalog['concepts'][concept]['name'],values={k:values.get(k) for k in names},locator=json.loads(n['props']['locator_json']),evidence_ids=result['entity_evidence'][node_id])
    for anchor in roots:
        if anchor in visited:continue
        queue=deque([(anchor,[])])
        while queue:
            concept,route=queue.popleft()
            if concept in visited:continue
            visited.add(concept)
            if route:
                paths=[dict(nodes=[n['id']],edges=[]) for n in selected[anchor]]
                route_details=[]
                for start,end,step in route:
                    role=catalog['relations'][step.relation];allowed={n['id'] for n in selected[end]};expanded=[]
                    for path in paths:
                        for neighbor,edge_id in indexed[role['semantic_id']][path['nodes'][-1]]:
                            if neighbor not in allowed:continue
                            expanded.append(dict(nodes=path['nodes']+[neighbor],edges=path['edges']+[edge_id]))
                            if len(expanded)>MAX_CONNECTION_PATHS:raise ValueError('Connection path bound exceeded; narrow the scope rather than report partial counts')
                    paths=expanded
                    route_details.append(dict(relation=step.relation,name=role.get('name',step.relation),semantic_id=role['semantic_id'],from_concept=start,to_concept=end,published_from=role['from_concept'],published_to=role['to_concept'],scope=role.get('scope'),cardinality=role.get('cardinality','unknown')))
                matched_sources={p['nodes'][0] for p in paths};matched_targets={p['nodes'][-1] for p in paths}
                groups.append(dict(from_concept=anchor,to_concept=concept,from_name=catalog['concepts'][anchor]['name'],to_name=catalog['concepts'][concept]['name'],route=route_details,matched_paths=len(paths),distinct_source_records=len(matched_sources),distinct_target_records=len(matched_targets),unmatched_source_records=len(selected[anchor])-len(matched_sources),unmatched_target_records=len(selected[concept])-len(matched_targets),examples=[dict(nodes=[preview(i) for i in p['nodes']],edge_ids=p['edges'],evidence_ids=sorted({e for i in p['nodes'] for e in result['entity_evidence'][i]})) for p in paths[:5]],qualification='Observed paths in the approved snapshot; contextual association does not establish global identity, adjudication or cash receipt.'))
            for neighbor,step in adjacency[concept]:
                if neighbor not in visited:queue.append((neighbor,route+[(concept,neighbor,step)]))
    return sorted(groups,key=lambda g:(-len(g['route']),g['from_concept'],g['to_concept']))


def retrieve(knowledge, plan, embed, trace):
    plan=validate_plan(plan,knowledge.catalog);g=knowledge.graph;version=knowledge.version
    if knowledge.catalog.get('graph_version') and plan.mode!='unanswerable' and plan.request is None:raise ValueError('New production retrieval requires a locked question request; historical answers remain read-only')
    selected={};paths=[];citations={};entity_evidence=defaultdict(list);selection_audit={}
    scopes=([(plan.root_concept,plan.filters,plan.filter_groups)] if plan.root_concept else [])+[(s.concept,s.filters,s.filter_groups) for s in plan.additional_scopes]
    from ontoweave.qa_request import primary_concepts
    primary=primary_concepts(plan,[c for c,_,_ in scopes])
    def source_allowed(node,concept):
        return not plan.source_ids or concept not in primary or node['props'].get('source_id') in plan.source_ids
    for concept,filters,groups in scopes:
        rows=g.run('entities',version=version,concept=concept,limit=MAX_ENTITIES+1)
        if len(rows)>MAX_ENTITIES:raise ValueError('Entity bound exceeded; narrow the question')
        selected[concept]=[n for n in rows if source_allowed(n,concept) and matches(n,filters,knowledge.catalog,groups)]
        selection_audit[concept]=dict(examined_ids=sorted(n['id'] for n in rows),initial_selected_ids=sorted(n['id'] for n in selected[concept]),bound_exceeded=False)
        trace.event('tool',name='graph_entities',concept=concept,examined=len(rows),selected=len(selected[concept]))
    for step in plan.traversals:
        sources=selected[step.from_concept];ids={n['id'] for n in sources};r=knowledge.catalog['relations'][step.relation]
        edges=g.run('links',version=version,semantic=r['semantic_id'],ids=sorted(ids),limit=MAX_EDGES+1)
        if len(edges)>MAX_EDGES:raise ValueError('Relationship bound exceeded')
        forward=step.from_concept==r['from_concept'];target_ids={e['end'] if forward else e['start'] for e in edges}
        if len(target_ids)>MAX_ENTITIES:raise ValueError('Traversal target bound exceeded')
        targets=g.run('entity_ids',version=version,ids=sorted(target_ids),limit=MAX_ENTITIES+1)
        if any(t['props']['concept_key']!=step.to_concept for t in targets):raise ValueError('Traversal endpoint concept mismatch')
        existing={n['id'] for n in selected[step.to_concept]} if step.to_concept in selected else None
        targets=[t for t in targets if (existing is None or t['id'] in existing) and source_allowed(t,step.to_concept) and matches(t,step.filters,knowledge.catalog,step.filter_groups)];allowed={n['id'] for n in targets}
        edges=[e for e in edges if (e['end'] if forward else e['start']) in allowed]
        matched={e['start'] if forward else e['end'] for e in edges}
        if step.retain_sources!='all':selected[step.from_concept]=[n for n in sources if (n['id'] in matched)==(step.retain_sources=='matched')]
        if step.retain_sources=='unmatched':targets=[];edges=[]
        selected[step.to_concept]=targets;paths.extend(edges)
        trace.event('tool',name='graph_traversal',relation=step.relation,sources=len(sources),targets=len(targets),edges=len(edges),unmatched_sources=len(ids-matched),preselected_target_intersected=existing is not None)
    # A later predicate may restrict a preselected cohort. Do not retain edges
    # outside the final observed scopes or manufacture links between equal values.
    selected_ids={n['id'] for rows in selected.values() for n in rows}
    paths=[e for e in paths if e['start'] in selected_ids and e['end'] in selected_ids]
    all_ids={n['id'] for rows in selected.values() for n in rows}
    if len(all_ids)>2000:raise ValueError('Evidence cohort bound exceeded')
    supporting=g.run('evidence',version=version,ids=sorted(all_ids),limit=2001) if all_ids else []
    if len(supporting)>2000:raise ValueError('Evidence result bound exceeded')
    for row in supporting:
        entity_evidence[row['entity']].append(row['evidence']);citations[row['evidence']]=citation(knowledge,row['evidence'])
    if any(not entity_evidence[i] for i in all_ids):raise ValueError('Entity lacks original source evidence')
    role_summaries=[]
    for step in plan.traversals:
        role=knowledge.catalog['relations'][step.relation]
        proof_ids={e['end'] for e in getattr(knowledge,'material',{}).get('edges',[]) if e['start']==role['semantic_id'] and e['props']['kind']=='SUPPORTED_BY'}
        for eid in proof_ids:citations[eid]=citation(knowledge,eid)
        role_summaries.append(dict(relation=step.relation,name=role.get('name',step.relation),from_name=knowledge.catalog['concepts'][role['from_concept']]['name'],to_name=knowledge.catalog['concepts'][role['to_concept']]['name'],semantic_id=role['semantic_id'],observed_edges=sum(e['props']['semantic_id']==role['semantic_id'] for e in paths),cardinality=role.get('cardinality','unknown'),scope=role.get('scope'),definition_evidence_ids=sorted(proof_ids)))
    documents=[]
    if plan.vector_query and not (plan.document and plan.document.coverage=='complete'):
        page_scope={eid for eid in citations if citations[eid]['locator']['kind']=='pdf_page'}
        if not page_scope and (plan.document or plan.root_concept):
            trace.event('tool',name='vector_scope_empty',reason='No authorized document pages in selected scope; no query embedding requested')
        else:
            documents=g.vector(version,embed(plan.vector_query),10)
            if page_scope:documents=[hit for hit in documents if hit['evidence_id'] in page_scope]
        documents=documents[:5]
        for hit in documents:
            chunk=knowledge.nodes.get(hit['id'])
            if not chunk or chunk['kind']!='Chunk' or chunk['props']['evidence_id']!=hit['evidence_id'] or chunk['props']['text']!=hit['text']:raise ValueError('Vector result is not approved source evidence')
            e=citation(knowledge,hit['evidence_id']);text=e['observed_content']['text']
            if text[hit['start']:hit['end']]!=hit['text'] or json.loads(hit['locator_json'])!=e['locator']:raise ValueError('Vector evidence offsets/page mismatch')
            citations[hit['evidence_id']]=e
        trace.event('tool',name='vector_similarity',hits=len(documents),query=plan.vector_query)
    measures=[]
    for measure in plan.measures:
        for result in calculate(selected[measure.concept],measure):
            result['evidence_ids']=sorted({e for i in result['entity_ids'] for e in entity_evidence[i]})
            measures.append(result)
    trace.event('tool',name='deterministic_calculation',measures=len(measures),grain='deduplicated original source record; decimals; unknowns retained')
    transformations=[]
    scopes=scopes+[(s.to_concept,s.filters,s.filter_groups) for s in plan.traversals]
    for concept,filters,groups in scopes:
        for f in list(filters)+[item for group in groups for item in group.filters]:
            if f.operator.startswith('date_'):
                for n in selected.get(concept,[]):
                    original=json.loads(n['props']['values_json']).get(f.property)
                    if original is not None:transformations.append(dict(entity_id=n['id'],property=f.property,original=original,normalized_date=observed_date(original),method='ISO_or_compact_ISO_date_predicate_only; source_value_unchanged'))
    result=dict(selections=selected,paths=paths,documents=documents,calculations=measures,citations=citations,entity_evidence=dict(entity_evidence),query_transformations=transformations,version=version,relationship_summaries=role_summaries,selection_audit=selection_audit)
    result['connections']=connection_groups(knowledge,plan,result)
    if plan.document:
        from ontoweave.qa_documents import read_document_observations,related_source_differences
        result['document_statements'],result['document_coverage']=read_document_observations(knowledge,plan,result)
        result['source_differences']=related_source_differences(knowledge,plan,result,result['document_statements'])
        trace.event('tool',name='original_document_evidence',pages_scanned=result['document_coverage']['pages_scanned'],matched_pages=len(result['document_statements']),coverage_complete=result['document_coverage']['complete'])
    if plan.traversals:trace.event('tool',name='verified_connection_paths',routes=len(result['connections']),complete_path_bound=MAX_CONNECTION_PATHS)
    return result


def citation(knowledge,eid):
    n=knowledge.nodes.get(eid)
    if not n or n['kind']!='Evidence':raise ValueError('Unknown source evidence ID')
    p=n['props']
    return dict(evidence_id=eid,locator=json.loads(p['locator_json']),observed_content=json.loads(p['content_json']),fingerprint=p['fingerprint'],source_id=p['source_id'],graph_reference=dict(version=knowledge.version,node_id=eid),status='verbatim observed source evidence; semantic mapping approved separately')
