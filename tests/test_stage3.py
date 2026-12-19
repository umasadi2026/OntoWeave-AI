"""Synthetic offline integration tests; explicit test-human decisions never touch live data."""
import json
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from langchain_core.messages import AIMessage,HumanMessage
from ontoweave.discovery_agents import DiscoveryResult,ExtractedField
from ontoweave.discovery_graph import DiscoveryWorkflow
from ontoweave.discovery_store import DiscoveryStore
from ontoweave.llm_budget import Budget,BudgetStop
from ontoweave.repository import connect,REGISTRIES
from ontoweave.semantic_models import MappingPlan
from ontoweave.semantic_agent import SemanticAgent
from ontoweave.trusted_registry import TrustedRegistry


def test_plan(context):
    wanted={a:r for a,r in context.assets.items() if r['physical_name'] in ('S01/items','S02/items.csv')}
    concepts=[];mappings=[];concept_keys={}
    for i,(alias,asset) in enumerate(wanted.items()):
        key='concept_'+str(i);concept_keys[asset['asset_id']]=key
        tag=next(t for t,e in context.evidence.items() if e['asset_id']==asset['asset_id'] and e['evidence_type']=='schema')
        citation=dict(evidence=tag,quote=None,pointer='/columns')
        concepts.append(dict(key=key,name='Observed '+asset['physical_name'],definition='Unapproved synthetic concept',assets=[alias],citations=[citation],uncertainty='Test interpretation only'))
        mappings.append(dict(key='mapping_'+str(i),concept=key,property_name='observed_identifier',asset=alias,field='id',
            discovery_candidate=None,transform='identity_v1',value_type='text',citations=[citation],uncertainty='Human review required'))
    candidate_alias,entry=next((a,e) for a,e in context.candidates.items() if e['record_id'].startswith('RelationshipCandidate:') and
        {e['record']['from_reference'],e['record']['to_reference']}==set(concept_keys))
    record=entry['record'];tag=next(t for t,e in context.evidence.items() if e['evidence_id']==record['evidence_ids'][0])
    citation=dict(evidence=tag,quote=None,pointer='/shared_distinct')
    relation=dict(key='link',name='Proposed observed link',from_concept=concept_keys[record['from_reference']],to_concept=concept_keys[record['to_reference']],
        discovery_candidate=candidate_alias,cardinality=entry['disposition']['details']['measured_cardinality'],citations=[citation],uncertainty='Structural overlap only')
    members=[]
    for asset_id in concept_keys:
        members.append(next(t for t,e in context.evidence.items() if e['asset_id']==asset_id and e['evidence_type']=='record' and e['observed_content']['id']=='A'))
    return MappingPlan.model_validate(dict(concepts=concepts,mappings=mappings,relations=[relation],
        entity_associations=[dict(key='entity',members=members,discovery_candidate=candidate_alias,rationale='Synthetic test proposal only',
            citations=[dict(evidence=t,quote=None,pointer='/id') for t in members],uncertainty='No automatic identity approval')],
        rules=[dict(key='rule',description='Observed relationship is scoped to this snapshot',relation='link',citations=[citation],uncertainty='Not a production rule')],
        findings=[dict(key='finding',statement='Synthetic observation available',scope='Synthetic fixture snapshot only',citations=[citation],limitations='Not actual business knowledge')],
        exceptions=[],limitations=['Synthetic fixture; not a business acceptance test']))


class Stage3Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        db=self.root/'data/sources/S01_clinical/clinical_system.db';db.parent.mkdir(parents=True)
        with connect(db) as con:
            con.executescript("CREATE TABLE items(id TEXT PRIMARY KEY,value TEXT); INSERT INTO items VALUES ('A','alpha'),('B','beta'); CREATE TABLE events(id TEXT PRIMARY KEY,ts TEXT,event TEXT,ref TEXT,message TEXT); INSERT INTO events VALUES ('T1','2024-01-01T01:00:00','TRANSFER','A','Sent reference'),('T2','2024-01-02T01:00:00','RECEIVED','B','Acknowledged reference');")
        csv=self.root/'data/sources/S02_revenue_cycle';csv.mkdir(parents=True)
        (csv/'items.csv').write_text('id,value\nA,first\nB,second\n',encoding='utf-8')
        pdf=self.root/'data/sources/S03_documents';pdf.mkdir(parents=True)
        import pymupdf
        with pymupdf.open() as doc:
            doc.new_page().insert_text((30,30),'Synthetic notice\nReported value $12.30\nNot proof of receipt')
            doc.save(pdf/'notice.pdf')
        (self.root/'config').mkdir();(self.root/'config/runtime_business_context.md').write_text('Neutral fictional fixture context',encoding='utf-8')
        self.barrier=threading.Barrier(3);self.semantic_calls=0

    def branches(self,agent):
        self.barrier.wait(timeout=20)
        agent.prepare()
        fields=[]
        if agent.agent_id=='A03':
            page=agent.pages[0];quote=page['text'].splitlines()[0]
            fields=[ExtractedField(evidence=page['evidence'],proposed_name='Document heading',source_quote=quote,raw_value=quote,value_type='text',uncertainty='Synthetic test only')]
        if agent.agent_id=='A04':agent.structured.operational('S01/events','event','ts','message')
        agent.accept_valid_items(DiscoveryResult(findings=[],fields=fields,associations=[],limitations=[]))

    def semantic(self,context):
        self.semantic_calls+=1;return test_plan(context)

    def workflow(self):return DiscoveryWorkflow(self.root,branch_runner=self.branches,semantic_runner=self.semantic)

    def test_semantic_relationship_revision_preserves_changed_endpoint_versions(self):
        flow=self.workflow();flow.start('test_endpoint_revision')
        packet=flow.store.proposal('test_endpoint_revision');context=flow.store.context('test_endpoint_revision',packet)
        agent=SemanticAgent(self.root,context.run_id)
        with connect(agent.store.repo.path) as db:
            before=dict(db.execute('SELECT record_id,payload FROM records WHERE run_id=?',(context.run_id,)))
        revised=packet['plan'].model_copy(deep=True);revised.concepts[0].definition='Revised synthetic concept provenance'
        agent.persist_candidates(context.validate(revised),context)
        with connect(agent.store.repo.path) as db:
            after=dict(db.execute('SELECT record_id,payload FROM records WHERE run_id=?',(context.run_id,)))
            rels=[json.loads(payload) for key,payload in after.items() if key.startswith('RelationshipCandidate:') and json.loads(payload)['discovery_method']=='A05_declarative_plan']
        self.assertTrue(all(after[key]==value for key,value in before.items()))
        self.assertEqual(len(rels),2);self.assertEqual(len({(r['from_reference'],r['to_reference']) for r in rels}),2)
        agent.persist_candidates(revised,context)
        with connect(agent.store.repo.path) as db:
            self.assertEqual(after,dict(db.execute('SELECT record_id,payload FROM records WHERE run_id=?',(context.run_id,))))

    def scope_fixture(self):
        from ontoweave.semantic_models import PlanException
        def semantic(context):
            self.semantic_calls+=1;plan=test_plan(context)
            for key in ('repair','quarantine'):
                plan.exceptions.append(PlanException(key=key,description='Synthetic uncertainty',affected=[plan.concepts[0].key],
                    citations=plan.concepts[1].citations,recommended_action='Review'))
            return plan
        flow=DiscoveryWorkflow(self.root,branch_runner=self.branches,semantic_runner=semantic)
        flow.start('test_remediation');packet=flow.store.proposal('test_remediation')
        corrections={'repair':dict(citations=[c.model_dump() for c in packet['plan'].concepts[0].citations],reason='Actual source supports scoped synthetic uncertainty')}
        quarantine={'quarantine':'No original evidence proves the whole synthetic statement'}
        return flow,packet,corrections,quarantine

    def test_offline_remediation_preserves_history_and_reinterrupts_without_approval(self):
        flow,parent,corrections,quarantine=self.scope_fixture();old=flow.status('test_remediation')
        args=('test_remediation',1,parent['content_hash'],corrections,quarantine,'Technical test operator')
        result=flow.remediate_exceptions(*args)
        self.assertEqual(result['state']['proposal_version'],2);self.assertTrue(result['interrupts'])
        self.assertNotEqual(result['interrupts'][0]['id'],old['interrupts'][0]['id'])
        restarted=DiscoveryWorkflow(self.root);review=restarted.store.review_packet('test_remediation')
        self.assertEqual(review['approval_blockers'],[]);self.assertEqual(len(review['quarantined_findings']),1)
        self.assertFalse(review['quarantined_findings'][0]['eligible']);self.assertFalse(review['remediation_history'][0]['approval'])
        self.assertEqual(restarted.store.proposal('test_remediation',1)['content_hash'],parent['content_hash'])
        self.assertEqual(restarted.remediate_exceptions(*args)['interrupts'],result['interrupts'])
        self.assertEqual(self.semantic_calls,1);self.assertTrue(all(v==0 for v in self.counts().values()))
        with connect(restarted.store.repo.path) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM human_decisions').fetchone()[0],0)
            with self.assertRaises(Exception):db.execute('DELETE FROM workflow_remediations')
        with self.assertRaisesRegex(ValueError,'Stale review'):restarted.store.submit_decision('test_remediation',1,parent['content_hash'],'approve','Synthetic reviewer')
        with self.assertRaisesRegex(ValueError,'No persisted human decision'):restarted.resume('test_remediation')

    def test_invalid_remediation_is_atomic_and_committed_revision_recovers_after_restart(self):
        flow,parent,corrections,quarantine=self.scope_fixture()
        invalid=json.loads(json.dumps(corrections));invalid['repair']['citations'][0]['evidence']='missing'
        with self.assertRaises(ValueError):flow.remediate_exceptions('test_remediation',1,parent['content_hash'],invalid,quarantine,'Technical test operator')
        self.assertEqual(flow.store.proposal('test_remediation')['version'],1);self.assertEqual(flow.store.remediation_history('test_remediation'),[])
        args=('test_remediation',1,parent['content_hash'],corrections,quarantine,'Technical test operator')
        flow.store.remediate_exceptions(*args)  # Simulate stopping after the atomic DB commit, before checkpoint rebinding.
        restarted=DiscoveryWorkflow(self.root);result=restarted.remediate_exceptions(*args)
        self.assertEqual(result['state']['proposal_version'],2);self.assertTrue(result['interrupts'])
        self.assertEqual(len(restarted.store.remediation_history('test_remediation')),1)

    def test_runtime_bindings_preserve_document_values_and_validate_transforms(self):
        def semantic(context):
            from ontoweave.semantic_wire import SemanticWire
            wire=SemanticWire(context);raw=wire.encode_for_test(test_plan(context))
            document=next(k for k,v in wire.bindings.items() if v['discovery_candidate'])
            raw['mappings'].append(dict(key='document_mapping',concept=raw['concepts'][0]['key'],
                property_name='document_heading',source_binding=document,uncertainty='Synthetic document proposal'))
            plan=wire.decode(raw)
            self.assertEqual(plan.mappings[-1].citations[0].quote,'Synthetic notice')
            invalid=plan.model_dump();invalid['mappings'][-1]['transform']='date_iso_v1'
            with self.assertRaisesRegex(ValueError,'already-validated normalized values'):context.validate(invalid)
            timestamp=next(k for k,v in wire.bindings.items() if v['field']=='ts')
            invalid=json.loads(json.dumps(raw));invalid['mappings'][0].update(source_binding=timestamp,transform='date_iso_v1',value_type='date')
            with self.assertRaisesRegex(ValueError,'does not support'):wire.decode(invalid)
            invalid=json.loads(json.dumps(raw));relation=invalid['relations'][0]
            relation['from_concept'],relation['to_concept']=relation['to_concept'],relation['from_concept']
            with self.assertRaisesRegex(ValueError,'measured candidate'):wire.decode(invalid)
            return plan
        DiscoveryWorkflow(self.root,branch_runner=self.branches,semantic_runner=semantic).start('test_bindings')

    def test_registry_reuse_exposes_latest_approved_version_without_historical_fallback(self):
        flow=self.workflow();flow.start('test_registry_v1');packet=flow.store.proposal('test_registry_v1')
        decision=flow.store.submit_decision('test_registry_v1',1,packet['content_hash'],'approve','Synthetic reviewer')
        flow.resume('test_registry_v1',decision)
        def revised(context):
            plan=test_plan(context);plan.concepts[0].definition='Revised synthetic interpretation';return plan
        second=DiscoveryWorkflow(self.root,branch_runner=self.branches,semantic_runner=revised)
        second.start('test_registry_v2');packet=second.store.proposal('test_registry_v2')
        decision=second.store.submit_decision('test_registry_v2',1,packet['content_hash'],'approve','Synthetic reviewer')
        second.resume('test_registry_v2',decision)
        with connect(second.registry.path) as db:
            sid=db.execute('SELECT stable_id FROM trusted_semantics WHERE version=2').fetchone()[0]
            self.assertEqual(db.execute('SELECT count(*) FROM trusted_semantics WHERE stable_id=?',(sid,)).fetchone()[0],2)
        versions=[r['version'] for r in second.registry.valid_records() if r['stable_id']==sid]
        self.assertEqual(versions,[2])
        with connect(second.registry.path) as db:db.execute('UPDATE trusted_semantics SET status=? WHERE stable_id=? AND version=2',('needs_review',sid))
        self.assertFalse(any(r['stable_id']==sid for r in second.registry.valid_records()))

    def test_unrelated_exception_citations_require_human_correction_before_approval(self):
        from ontoweave.semantic_models import PlanException
        def semantic(context):
            plan=test_plan(context)
            plan.exceptions.append(PlanException(key='scope_issue',description='Synthetic uncertainty',
                affected=[plan.concepts[0].key],citations=plan.concepts[1].citations,recommended_action='Review source scope'))
            return plan
        flow=DiscoveryWorkflow(self.root,branch_runner=self.branches,semantic_runner=semantic)
        flow.start('test_scope');packet=flow.store.proposal('test_scope')
        self.assertEqual(flow.store.review_packet('test_scope')['approval_blockers'][0]['item'],'scope_issue')
        with self.assertRaisesRegex(ValueError,'source-scope citation blockers'):
            flow.store.submit_decision('test_scope',1,packet['content_hash'],'approve','Synthetic reviewer')
        corrected=packet['plan'].model_dump();corrected['exceptions'][0]['citations']=corrected['concepts'][0]['citations']
        decision=flow.store.submit_decision('test_scope',1,packet['content_hash'],'correct','Synthetic reviewer',corrected)
        result=flow.resume('test_scope',decision);self.assertTrue(result['interrupts'])
        self.assertEqual(flow.store.review_packet('test_scope')['approval_blockers'],[])
        packet=flow.store.proposal('test_scope')
        decision=flow.store.submit_decision('test_scope',2,packet['content_hash'],'approve','Synthetic reviewer')
        self.assertEqual(flow.resume('test_scope',decision)['state']['review_status'],'Approved')

    def counts(self):
        with connect(self.root/'runtime/registries.sqlite3') as db:return {t:db.execute(f'SELECT count(*) FROM {t}').fetchone()[0] for t in REGISTRIES}

    def test_parallel_checkpoint_restart_explicit_approval_and_registry_idempotence(self):
        flow=self.workflow();result=flow.start('test_approval')
        self.assertEqual(set(result['state']['agents']),{'A02','A03','A04'})
        self.assertEqual(len(result['interrupts']),1);self.assertTrue(all(n==0 for n in self.counts().values()))
        restarted=DiscoveryWorkflow(self.root)
        self.assertEqual(restarted.status('test_approval')['state']['proposal_version'],1)
        packet=restarted.store.proposal('test_approval')
        decision=restarted.store.submit_decision('test_approval',1,packet['content_hash'],'approve','Explicit synthetic test reviewer')
        result=restarted.resume('test_approval',decision)
        self.assertEqual(result['state']['review_status'],'Approved');self.assertFalse(result['interrupts'])
        self.assertTrue(all(n>0 for n in self.counts().values()))
        with connect(restarted.store.repo.path) as db:
            bound_hash,refs=db.execute('SELECT content_hash,registry_refs FROM approved_plan_bindings').fetchone()
            self.assertEqual(bound_hash,packet['content_hash']);self.assertTrue(json.loads(refs))
        with connect(restarted.registry.path) as db:
            rows=db.execute('SELECT stable_id,payload FROM trusted_semantics').fetchall()
            ids={row[0] for row in rows}
            for _,payload in rows:
                canonical=json.loads(payload)['canonical']
                for key in ('concept','from_concept','to_concept','relation'):
                    if canonical.get(key):self.assertIn(canonical[key],ids)
        before=self.counts();restarted.resume('test_approval',decision)
        restarted.registry.approve(restarted.store,'test_approval',packet,restarted.store.decision(decision))
        self.assertEqual(before,self.counts());self.assertEqual(self.semantic_calls,1)

    def test_correction_creates_version_and_requires_fresh_human_approval(self):
        flow=self.workflow();flow.start('test_correct');packet=flow.store.proposal('test_correct')
        edited=packet['plan'].model_dump();edited['concepts'][0]['definition']='Corrected by synthetic human reviewer'
        decision=flow.store.submit_decision('test_correct',1,packet['content_hash'],'correct','Synthetic reviewer',edited)
        fresh=DiscoveryWorkflow(self.root);result=fresh.resume('test_correct',decision)
        self.assertEqual(result['state']['proposal_version'],2);self.assertEqual(len(result['interrupts']),1)
        self.assertTrue(all(n==0 for n in self.counts().values()))
        with self.assertRaises(ValueError):fresh.store.submit_decision('test_correct',1,packet['content_hash'],'approve','Synthetic reviewer')
        packet2=fresh.store.proposal('test_correct')
        approve=fresh.store.submit_decision('test_correct',2,packet2['content_hash'],'approve','Synthetic reviewer')
        fresh.resume('test_correct',approve)
        with connect(fresh.registry.path) as db:
            for payload, in db.execute('SELECT payload FROM trusted_semantics'):
                self.assertEqual(json.loads(payload)['proposal_hash'],packet2['content_hash'])
        self.assertEqual(self.semantic_calls,1)

    def test_reject_persists_without_registry_writes(self):
        flow=self.workflow();flow.start('test_reject');packet=flow.store.proposal('test_reject')
        decision=flow.store.submit_decision('test_reject',1,packet['content_hash'],'reject','Synthetic reviewer')
        forged=flow.store.decision(decision);forged['action']='approve'
        with self.assertRaises(ValueError):flow.registry.approve(flow.store,'test_reject',packet,forged)
        result=DiscoveryWorkflow(self.root).resume('test_reject',decision)
        self.assertEqual(result['state']['review_status'],'Rejected')
        self.assertTrue(all(n==0 for n in self.counts().values()))

    def test_invalid_corrections_and_source_changes_cannot_be_approved(self):
        flow=self.workflow();flow.start('test_invalid');packet=flow.store.proposal('test_invalid')
        invalid=packet['plan'].model_dump();invalid['mappings'][0]['field']='nonexistent'
        with self.assertRaises(ValueError):flow.store.submit_decision('test_invalid',1,packet['content_hash'],'correct','Synthetic reviewer',invalid)
        invalid=packet['plan'].model_dump();invalid['relations'][0]['citations']=invalid['mappings'][0]['citations']
        with self.assertRaises(ValueError):flow.store.submit_decision('test_invalid',1,packet['content_hash'],'correct','Synthetic reviewer',invalid)
        with (self.root/'data/sources/S02_revenue_cycle/items.csv').open('a') as handle:handle.write('\n')
        with self.assertRaises(ValueError):flow.store.submit_decision('test_invalid',1,packet['content_hash'],'approve','Synthetic reviewer')
        self.assertTrue(all(n==0 for n in self.counts().values()))

    def test_failed_branch_never_runs_a05_or_creates_approval(self):
        def branches(agent):
            if agent.agent_id=='A02':raise ValueError('Synthetic branch failure')
            agent.prepare()
            if agent.agent_id=='A04':agent.structured.operational('S01/events','event','ts','message')
        flow=DiscoveryWorkflow(self.root,branch_runner=branches,semantic_runner=self.semantic)
        with self.assertRaises(ValueError):flow.start('test_failure')
        self.assertEqual(self.semantic_calls,0);self.assertTrue(all(n==0 for n in self.counts().values()))

    def test_forged_resume_cannot_approve(self):
        flow=self.workflow();flow.start('test_forged')
        with self.assertRaises(ValueError):flow.resume('test_forged','approve')
        self.assertTrue(all(n==0 for n in self.counts().values()))

    def test_changed_support_marks_approved_findings_needs_review(self):
        flow=self.workflow();flow.start('test_stale');packet=flow.store.proposal('test_stale')
        decision=flow.store.submit_decision('test_stale',1,packet['content_hash'],'approve','Synthetic reviewer');flow.resume('test_stale',decision)
        with (self.root/'data/sources/S02_revenue_cycle/items.csv').open('a') as handle:handle.write('\n')
        flow.registry.valid_records()
        with connect(flow.registry.path) as db:
            self.assertEqual(db.execute("SELECT status FROM validated_findings").fetchone()[0],'needs_review')

    def test_parallel_budget_reserves_inflight_requests(self):
        flow=self.workflow();flow.start('budget_fixture')
        run=flow.store.thread('budget_fixture')['run_id'];store=DiscoveryStore(self.root,run,'A05')
        budget=Budget(self.root/'runtime/test_usage.sqlite3',target='0.004',allow_parallel=True)
        entered=threading.Event();release=threading.Event()
        class Model:
            def invoke(self,*args,**kwargs):
                entered.set();release.wait(10)
                return AIMessage(content='test',usage_metadata=dict(input_tokens=10,output_tokens=5,total_tokens=15))
        with ThreadPoolExecutor(max_workers=1) as pool:
            future=pool.submit(budget.invoke,Model(),[HumanMessage(content='first')],{},100,store)
            self.assertTrue(entered.wait(5))
            try:
                with self.assertRaises(BudgetStop):budget.invoke(Model(),[HumanMessage(content='second')],{},100,store)
            finally:release.set()
            future.result()
        self.assertEqual(budget.totals()['requests'],1)

    def test_a05_real_langchain_interface_offline_then_persistent_interrupt(self):
        calls=[]
        def semantic(context):
            plan=test_plan(context)
            from ontoweave.semantic_wire import SemanticWire
            raw=SemanticWire(context).encode_for_test(plan)
            class Model:
                def bind_tools(self,tools,**kwargs):
                    self.tools=tools;return self
                def invoke(self,*args,**kwargs):
                    calls.append(1)
                    return AIMessage(content='',tool_calls=[dict(name='MappingPlan',args=raw,id='test-plan')],
                        usage_metadata=dict(input_tokens=20,output_tokens=10,total_tokens=30))
            return SemanticAgent(self.root,context.run_id).run(context,Model(),Budget(self.root/'runtime/stage3_usage.sqlite3',allow_parallel=True))
        flow=DiscoveryWorkflow(self.root,branch_runner=self.branches,semantic_runner=semantic)
        result=flow.start('test_a05')
        self.assertEqual(len(calls),1);self.assertEqual(len(result['interrupts']),1)
        self.assertTrue(all(n==0 for n in self.counts().values()))

    def test_a05_invalid_output_is_bounded_without_canned_fallback(self):
        calls=[]
        def semantic(context):
            from ontoweave.semantic_wire import SemanticWire
            invalid=SemanticWire(context).encode_for_test(test_plan(context));invalid['mappings'][0]['source_binding']='nonexistent'
            class Model:
                def bind_tools(self,*args,**kwargs):return self
                def invoke(self,*args,**kwargs):
                    calls.append(1)
                    return AIMessage(content='',tool_calls=[dict(name='MappingPlan',args=invalid,id='bad-plan')],
                        usage_metadata=dict(input_tokens=20,output_tokens=10,total_tokens=30))
            return SemanticAgent(self.root,context.run_id).run(context,Model(),Budget(self.root/'runtime/stage3_usage.sqlite3',allow_parallel=True))
        flow=DiscoveryWorkflow(self.root,branch_runner=self.branches,semantic_runner=semantic)
        with self.assertRaises(ValueError):flow.start('test_a05_fail')
        self.assertEqual(len(calls),2);self.assertEqual(flow.store.thread('test_a05_fail')['status'],'Failed')
        self.assertTrue(all(n==0 for n in self.counts().values()))

    def test_unchanged_discovery_reuses_trusted_ids_without_duplicate_versions(self):
        flow=self.workflow()
        for thread in ('reuse_one','reuse_two'):
            flow.start(thread);packet=flow.store.proposal(thread)
            decision=flow.store.submit_decision(thread,packet['version'],packet['content_hash'],'approve','Synthetic explicit reviewer')
            flow.resume(thread,decision)
            if thread=='reuse_one':before=self.counts()
        self.assertEqual(before,self.counts())


if __name__=='__main__':unittest.main()
