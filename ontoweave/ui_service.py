"""Thin UI adapters over approved Stage 1–5 services; reads never start workflows."""
import copy
import csv
import json
import sqlite3
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from uuid import uuid4
from ontoweave.qa_retrieval import readonly, ReadGraph
from ontoweave.sources import Sources, stable_id
from ontoweave.repository import connect
from ontoweave.contracts import now

GROUPS=('concepts','mappings','relations','rules','entity_associations','findings')
AGENTS={'A01':'Supervisor','A02':'Structured Discovery','A03':'Document Intelligence','A04':'Operational Intelligence','A05':'Semantic Intelligence','A06':'Ontology & Graph'}


def candidate_label(item):
    return item.get('name') or item.get('property_name') or item.get('statement') or item.get('description') or item['key']


def selected_plan(plan, included, edits=None):
    """Keep original citations; explicitly return every consequential dependent deferral."""
    result=copy.deepcopy(plan);all_items={i['key']:i for g in GROUPS for i in plan[g]}
    if not set(included)<=set(all_items):raise ValueError('Unknown candidate selection')
    reasons={k:'Deferred by reviewer' for k in all_items if k not in included}
    for key,changes in (edits or {}).items():
        if key not in all_items:raise ValueError('Unknown correction candidate')
        allowed={'name','definition','description','statement','scope','uncertainty','limitations','property_name'}
        if not set(changes)<=allowed or not set(changes)<=set(all_items[key]):raise ValueError('Unsupported correction; original evidence/mapping contracts are protected')
        for group in GROUPS:
            for i in result[group]:
                if i['key']==key:i.update(changes)
    while True:
        previous=set(reasons)
        for i in result['mappings']:
            if i['concept'] in reasons:reasons[i['key']]='Its business concept is deferred'
        for c in result['concepts']:
            if not any(m['concept']==c['key'] and m['key'] not in reasons for m in result['mappings']):reasons[c['key']]='No included source mapping remains'
        for i in result['relations']:
            if i['from_concept'] in reasons or i['to_concept'] in reasons:reasons[i['key']]='An endpoint concept is deferred'
        for i in result['rules']:
            if i['relation'] in reasons:reasons[i['key']]='Its referenced relationship is deferred'
        if previous==set(reasons):break
    for group in GROUPS:result[group]=[i for i in result[group] if i['key'] not in reasons]
    if not result['concepts'] or not result['mappings']:raise ValueError('Include at least one business concept and its source mapping')
    return result,reasons


class UIService:
    def __init__(self,root):self.root=Path(root).resolve()
    def _rows(self,sql,params=(),database='metadata.sqlite3'):
        path=self.root/'runtime'/database
        if not path.exists():return []
        with readonly(path) as db:
            db.row_factory=sqlite3.Row
            return [dict(r) for r in db.execute(sql,params)]
    def runs(self):
        return self._rows('SELECT w.thread_id,w.run_id,w.snapshot_id,w.status,r.created_at FROM workflow_threads w JOIN runs r ON w.run_id=r.run_id ORDER BY r.created_at DESC LIMIT 50')
    def records(self,run,agent=None):
        rows=self._rows('SELECT record_id,kind,payload FROM records WHERE run_id=? ORDER BY kind,record_id LIMIT 12000',(run,))
        result=[]
        dispositions={r['record_id']:r for r in self._rows('SELECT d.record_id,d.state,d.reason FROM discovery_dispositions d WHERE d.run_id=? AND d.event_id=(SELECT max(x.event_id) FROM discovery_dispositions x WHERE x.run_id=d.run_id AND x.record_id=d.record_id)',(run,))}
        for row in rows:
            payload=json.loads(row['payload'])
            if agent and payload.get('agent_id')!=agent and not(agent=='A02' and row['kind'] in ('SourceAsset','AttributeMetadata')):continue
            result.append(dict(**row,record=payload,disposition=dispositions.get(row['record_id']),shared='agent_id' not in payload))
        return result
    def record(self,key,run=None):
        rows=self._rows('SELECT run_id,payload FROM records WHERE record_id=? ORDER BY CASE WHEN run_id=? THEN 0 ELSE 1 END LIMIT 1',(key,run))
        return json.loads(rows[0]['payload']) if rows else None
    def events(self,run,agent=None):
        return self._rows('SELECT agent_id,timestamp,elapsed_seconds,event_type,payload FROM execution_events WHERE run_id=? '+('AND agent_id=? ' if agent else '')+'ORDER BY event_id DESC LIMIT 200',(run,agent) if agent else (run,))
    def quarantined(self,run,agent):
        return self._rows('SELECT item_kind,payload,reason,timestamp FROM discovery_quarantine_items WHERE run_id=? AND agent_id=? ORDER BY timestamp DESC LIMIT 50',(run,agent))
    def source_overview(self):
        sources=Sources(self.root);files=sources.inventory();assets=[]
        for table in sources.tables():
            schema=sources.schema(table);assets.append(dict(source='S01',name=table,type='SQLite table',rows=schema['row_count'],columns=len(schema['columns'])))
        for f in files:
            name=Path(f['path']).name
            if f['source_id']=='S02':
                with sources.file('S02',name).open(encoding='utf-8-sig',newline='') as stream:
                    reader=csv.DictReader(stream);fields=reader.fieldnames;count=sum(1 for _ in reader)
                assets.append(dict(source='S02',name=name,type='CSV file',rows=count,columns=len(fields or [])))
            elif f['source_id']=='S03':assets.append(dict(source='S03',name=name,type='PDF document',rows=None,columns=None))
        registered={r['source_id'] for r in self._rows('SELECT source_id FROM source_registry')}
        return dict(files=files,assets=assets,registered=registered,structured_rows=sum(a['rows'] or 0 for a in assets),documents=sum(a['type']=='PDF document' for a in assets),tables=sum(a['type']=='SQLite table' for a in assets))
    def preview(self,source,name,page=1):
        sources=Sources(self.root)
        if source=='S01':return dict(schema=sources.schema(name),sample=sources.sample_table(name,10))
        if source=='S02':return sources.sample_csv(name,10)
        import pymupdf
        path=sources.file('S03',name)
        with pymupdf.open(path) as doc:
            if not 1<=page<=len(doc):raise ValueError('Page outside source document')
            return dict(text=doc[page-1].get_text(sort=True),pages=len(doc),image=doc[page-1].get_pixmap(matrix=pymupdf.Matrix(1,1)).tobytes('png'))
    def evidence_preview(self,locator):
        path=locator.get('path','');sources=Sources(self.root)
        for sid,base in sources.paths.items():
            target=(self.root/path).resolve()
            if sid=='S01' and target==base:
                table=locator.get('table')
                return self.preview(sid,table) if table in sources.tables() else None
            if sid in ('S02','S03') and target.parent==base:
                sources.file(sid,target.name)
                if sid=='S03':return self.preview(sid,target.name,locator.get('page') or 1)
                return self.preview(sid,target.name)
        raise ValueError('Evidence is outside registered source paths')
    def registry(self):
        result={}
        for table in ('golden_entities','trusted_semantics','validated_findings'):
            result[table]=self._rows('SELECT stable_id,version,status,payload FROM '+table+' ORDER BY stable_id,version',database='registries.sqlite3')
        return result
    def proposal(self,thread,version=None):
        rows=self._rows('SELECT version,content_hash,plan,manifest,created_at FROM workflow_proposals WHERE thread_id=? '+('AND version=? ' if version else '')+'ORDER BY version DESC LIMIT 1',(thread,version) if version else (thread,))
        if not rows:raise ValueError('No semantic proposal is available')
        row=rows[0];row['plan']=json.loads(row['plan']);row['manifest']=json.loads(row['manifest'])
        if stable_id('proposal',row['plan'],row['manifest'])!=row['content_hash']:raise ValueError('Persisted proposal hash mismatch')
        return row
    def decisions(self,thread):
        return self._rows('SELECT version,action,reviewer,created_at,decision_id FROM human_decisions WHERE thread_id=? ORDER BY version DESC',(thread,))
    def active(self):
        graph=ReadGraph(self.root)
        try:
            active=graph.active();version=active['version']
            if not version.startswith('publication:') or len(version)!=76:raise ValueError('Invalid active publication identity')
            material=json.loads((self.root/'runtime/publications'/(version.split(':')[1]+'.json')).read_text(encoding='utf-8'))
            body=dict(material);digest=body.pop('content_hash')
            if stable_id('compiled_content',body)!=digest or active['hash']!=digest:raise ValueError('Active artifact integrity mismatch')
            with graph.connection.driver.session(database=graph.connection.database,default_access_mode='READ') as session:
                from neo4j import Query
                stats=session.run(Query('MATCH (n:OWNode {app:$app,version:$version}) RETURN count(n) AS nodes,count(CASE WHEN n.kind="Entity" THEN 1 END) AS instances',timeout=15),app=graph.app,version=version).single().data()
                stats.update(session.run(Query('MATCH ()-[r:OW_LINK {app:$app,version:$version}]->() RETURN count(r) AS relationships,count(CASE WHEN r.kind="DOCUMENT_CLAIM_ASSOCIATION" THEN 1 END) AS document_links',timeout=15),app=graph.app,version=version).single().data())
            return dict(version=version,ontology=material['ontology'],stats=stats)
        finally:graph.close()
    @contextmanager
    def graph_session(self,expected):
        from neo4j import Query
        graph=ReadGraph(self.root)
        try:
            if graph.active()['version']!=expected:raise ValueError('Active graph changed; reload the workspace')
            with graph.connection.driver.session(database=graph.connection.database,default_access_mode='READ') as session:
                yield lambda query,**params:session.run(Query(query,timeout=15),app=graph.app,version=expected,**params).data()
        finally:graph.close()
    def graph_entities(self,version,concepts,sources,search='',limit=24):
        if not 1<=limit<=80 or len(search)>120:raise ValueError('Graph search exceeds limits')
        with self.graph_session(version) as read:
            return read('MATCH (n:OWNode {app:$app,version:$version,kind:"Entity"}) WHERE n.concept_key IN $concepts AND n.source_id IN $sources AND ($search="" OR toLower(n.values_json) CONTAINS toLower($search)) RETURN n.id AS id,properties(n) AS props ORDER BY n.id LIMIT $limit',concepts=concepts,sources=sources,search=search,limit=limit)
    def graph_links(self,version,ids,roles):
        if len(ids)>80:raise ValueError('Graph view limited to 80 nodes')
        with self.graph_session(version) as read:
            return read('MATCH (a:OWNode {app:$app,version:$version})-[r:OW_LINK {app:$app,version:$version}]->(b:OWNode {app:$app,version:$version}) WHERE a.id IN $ids AND b.id IN $ids AND r.kind IN ["INSTANCE_RELATION","DOCUMENT_CLAIM_ASSOCIATION"] AND r.semantic_id IN $roles RETURN r.id AS id,a.id AS start,b.id AS end,properties(r) AS props ORDER BY r.id LIMIT 201',ids=ids,roles=roles)
    def neighbors(self,version,node,concepts,sources,roles):
        with self.graph_session(version) as read:
            return read('MATCH (a:OWNode {app:$app,version:$version,id:$node})-[r:OW_LINK {app:$app,version:$version}]-(b:OWNode {app:$app,version:$version,kind:"Entity"}) WHERE r.kind IN ["INSTANCE_RELATION","DOCUMENT_CLAIM_ASSOCIATION"] AND r.semantic_id IN $roles AND b.concept_key IN $concepts AND b.source_id IN $sources RETURN DISTINCT b.id AS id,properties(b) AS props ORDER BY b.id LIMIT 16',node=node,concepts=concepts,sources=sources,roles=roles)
    def node_evidence(self,version,node):
        with self.graph_session(version) as read:
            return read('MATCH (n:OWNode {app:$app,version:$version,id:$node})-[:OW_LINK {app:$app,version:$version,kind:"SUPPORTED_BY"}]->(e:OWNode {app:$app,version:$version,kind:"Evidence"}) RETURN e.id AS id,properties(e) AS props LIMIT 12',node=node)
    def question_history(self):
        return self._rows('SELECT question_id,question,status,created_at FROM questions ORDER BY created_at DESC LIMIT 80',database='questions.sqlite3')
    def question(self,qid):
        rows=self._rows("SELECT payload FROM question_artifacts WHERE question_id=? AND name='verified_answer'",(qid,),database='questions.sqlite3')
        return json.loads(rows[0]['payload']) if rows else None
    def question_presentation_context(self,qid):
        """Same saved question's approved schema/retrieval, read-only; no new run."""
        rows=self._rows("SELECT name,payload FROM question_artifacts WHERE question_id=? AND name IN ('catalog','retrieval')",(qid,),database='questions.sqlite3')
        return {row['name']:json.loads(row['payload']) for row in rows}
    def question_events(self,qid):
        return self._rows('SELECT timestamp,event_type,elapsed_seconds,payload FROM question_events WHERE question_id=? ORDER BY id LIMIT 200',(qid,),database='questions.sqlite3')
    def budget(self,name='stage5_usage.sqlite3'):
        rows=self._rows('SELECT state,input_tokens,output_tokens,reserved_usd,actual_usd FROM api_requests',database=name)
        cost=sum((Decimal(r['actual_usd'] or r['reserved_usd']) for r in rows),Decimal(0))
        return dict(ceiling=str(cost),requests=len(rows),uncertain=sum(r['state']!='completed' for r in rows),input_tokens=sum(r['input_tokens'] or 0 for r in rows),output_tokens=sum(r['output_tokens'] or 0 for r in rows))
    @contextmanager
    def action(self,kind,token):
        """Durable click deduplication and one workspace operation at a time."""
        path=self.root/'runtime/ui_actions.sqlite3';path.parent.mkdir(parents=True,exist_ok=True)
        with connect(path) as db:
            db.execute('CREATE TABLE IF NOT EXISTS actions(token TEXT PRIMARY KEY,kind TEXT NOT NULL,status TEXT NOT NULL,started TEXT NOT NULL,finished TEXT,error_type TEXT)')
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT 1 FROM actions WHERE token=? OR status="Running"',(token,)).fetchone():raise ValueError('This action is already recorded or another workspace action is running; inspect history before retrying')
            db.execute('INSERT INTO actions VALUES (?,?,?, ?,NULL,NULL)',(token,kind,'Running',now()))
        try:yield
        except Exception as exc:
            with connect(path) as db:db.execute('UPDATE actions SET status=?,finished=?,error_type=? WHERE token=?',('Failed',now(),type(exc).__name__,token))
            raise
        else:
            with connect(path) as db:db.execute('UPDATE actions SET status=?,finished=? WHERE token=?',('Completed',now(),token))
    def start_discovery(self,confirmed,token):
        if not confirmed:raise ValueError('Confirm the bounded discovery budget before execution')
        from ontoweave.discovery_graph import DiscoveryWorkflow
        with self.action('discovery',token):
            if any(r['status']=='Running' for r in self.runs()):raise ValueError('A discovery workflow is already running')
            flow=DiscoveryWorkflow(self.root);flow.budget.target=min(Decimal('0.50'),Decimal(self.budget('stage3_usage.sqlite3')['ceiling'])+Decimal('0.20'))
            return flow.start('wf-ui-'+uuid4().hex[:12])
    def review_continue(self,thread,version,digest,included,edits,reviewer):
        from ontoweave.discovery_graph import DiscoveryWorkflow
        flow=DiscoveryWorkflow(self.root);packet=flow.store.proposal(thread)
        if (version,digest)!=(packet['version'],packet['content_hash']):raise ValueError('Stale proposal; refresh and review the current version')
        replacement,deferred=selected_plan(packet['plan'].model_dump(),included,edits)
        context=flow.store.context(thread,packet);validated=context.validate(replacement)
        blockers=context.approval_blockers(validated)
        if blockers:raise ValueError('Evidence scope blockers require governed citation remediation before approval')
        if replacement!=packet['plan'].model_dump():
            decision=flow.store.submit_decision(thread,version,digest,'correct',reviewer,replacement);flow.resume(thread,decision)
        current=flow.store.proposal(thread)
        return dict(version=current['version'],content_hash=current['content_hash'],plan=current['plan'].model_dump(),deferred=deferred)
    def resume_discovery(self,thread,confirmed,token):
        if not confirmed:raise ValueError('Explicit resume and budget confirmation required')
        from ontoweave.discovery_graph import DiscoveryWorkflow
        with self.action('discovery_resume',token):
            flow=DiscoveryWorkflow(self.root);flow.budget.target=min(Decimal('0.50'),Decimal(self.budget('stage3_usage.sqlite3')['ceiling'])+Decimal('0.20'))
            state=flow.status(thread)
            if state['interrupts']:return flow.resume(thread)
            if state['next']:return flow.retry_pending(thread)
            raise ValueError('No pending checkpoint action; completed discovery is not rerun')
    def decide(self,thread,version,digest,reviewer,action,confirmed):
        if not confirmed or action not in ('approve','reject'):raise ValueError('Explicit reviewed confirmation is required')
        from ontoweave.discovery_graph import DiscoveryWorkflow
        flow=DiscoveryWorkflow(self.root)
        if flow.status(thread)['state'].get('publication_requested'):raise ValueError('Publication request is armed; approval alone must not publish')
        decision=flow.store.submit_decision(thread,version,digest,action,reviewer)
        return flow.resume(thread,decision)
    def publication_readiness(self,thread):
        packet=self.proposal(thread)
        if packet['version']!=4:return dict(ready=False,reason='The existing guarded publisher supports approved Version 4 only. Other proposal versions need an explicitly supported publication contract.')
        decisions=self.decisions(thread)
        if not any(d['version']==packet['version'] and d['action']=='approve' for d in decisions):return dict(ready=False,reason='This exact proposal has not been approved by a human reviewer.')
        active=self.active()
        if active['ontology']['proposal_hash']==packet['content_hash']:return dict(ready=False,reason='This proposal is already active. Its separately approved document links are preserved; replaying the base publication would not improve it.')
        from ontoweave.ontology_publisher import OntologyPublisher
        from ontoweave.publication_plan import EMBED_MODEL,DIMENSIONS
        material=OntologyPublisher(self.root).prepare(thread)
        texts=[c['text'] for c in material['chunks']]+[material['chunks'][0]['text'][:700]]
        with readonly(self.root/'runtime/stage4_usage.sqlite3') as db:
            missing=sum(not db.execute('SELECT 1 FROM embedding_cache WHERE cache_key=? AND model=? AND dimensions=?',(stable_id('embedding',EMBED_MODEL,DIMENSIONS,t),EMBED_MODEL,DIMENSIONS)).fetchone() for t in texts)
        return dict(ready=missing==0,reason='Cached embeddings verified; separate publication authorization is required.' if not missing else 'New embeddings require separately approved API expenditure through the existing Stage 4 path.',previous=active['version'],version=packet['version'],hash=packet['content_hash'])
    def publish(self,thread,readiness,confirmed,token):
        if not confirmed or not readiness.get('ready'):raise ValueError('Explicit ready-manifest publication confirmation required')
        from ontoweave.ontology_publisher import OntologyPublisher
        class CacheOnlyClient:
            @property
            def embeddings(self):return self
            def create(self,**kwargs):raise RuntimeError('New embedding calls are not authorized by the cache-only UI publication action')
        with self.action('publication',token):
            current=self.publication_readiness(thread)
            if current!=readiness:raise ValueError('Publication readiness changed; inspect it again')
            return OntologyPublisher(self.root,client=CacheOnlyClient()).publish(thread)
    def ask(self,question,confirmed,token):
        if not confirmed:raise ValueError('Confirm the question budget before sending')
        from ontoweave.graphrag_graph import QuestionWorkflow
        with self.action('question',token):
            ceiling=min(Decimal('0.50'),Decimal(self.budget()['ceiling'])+Decimal('0.20'))
            return QuestionWorkflow(self.root,budget_target=str(ceiling)).ask(question)
    def resume_question(self,qid,confirmed,token):
        if not confirmed:raise ValueError('Explicit saved-question resume and budget confirmation required')
        from ontoweave.graphrag_graph import QuestionWorkflow
        with self.action('question_resume',token):
            ceiling=min(Decimal('0.50'),Decimal(self.budget()['ceiling'])+Decimal('0.20'))
            return QuestionWorkflow(self.root,budget_target=str(ceiling)).resume(qid)
    def document_contract(self):
        folder=self.root/'runtime';path=folder/'eob_claim_link_contract_v2.json'
        if not path.exists():return None
        contract=json.loads(path.read_text(encoding='utf-8'));body=dict(contract);digest=body.pop('contract_hash')
        if stable_id('eob_claim_execution_contract',body)!=digest:raise ValueError('Document contract changed')
        result=dict(contract=contract)
        for name,key in [('document_link_approval.json','approval'),('document_link_dry_run.json','manifest'),('document_link_execution_receipt.json','receipt')]:
            path=folder/name
            if path.exists():result[key]=json.loads(path.read_text(encoding='utf-8'))
        return result
    def document_readiness(self,thread):
        state=self.document_contract()
        if not state or not state.get('approval'):raise ValueError('Separate contract approval is missing; this UI does not approve sidecar drafts automatically')
        from ontoweave.document_links import prepare
        _,_,manifest=prepare(self.root,thread,state['contract']['contract_hash'])
        current=self.active()
        return dict(manifest=manifest,ready=current['version']!=manifest['version'],reason='This document linkage is already active.' if current['version']==manifest['version'] else 'Exact approved contract and cached vectors validated. Publication still requires explicit manifest authorization.')
    def publish_document_links(self,thread,readiness,reviewer,confirmed,token):
        if not confirmed or not reviewer.strip() or len(reviewer)>120 or not readiness.get('ready'):raise ValueError('Explicit reviewer and exact-manifest authorization required')
        from ontoweave.document_links import prepare,execute,record_decision
        from ontoweave.ontology_publisher import immutable_json
        with self.action('document_publication',token):
            current=self.document_readiness(thread)
            if current!=readiness:raise ValueError('Document manifest readiness changed; review it again')
            manifest=current['manifest']
            authorization=dict(action='execute',reviewer=reviewer,manifest_hash=manifest['manifest_hash'],contract_hash=manifest['contract_hash'],timestamp=now())
            authorization['decision_id']=stable_id('document_link_execution_authorization',authorization)
            immutable_json(self.root/'runtime/document_link_execution_authorization.json',authorization)
            record_decision(self.root,authorization)
            return execute(self.root,thread,manifest['contract_hash'],manifest['manifest_hash'])
