"""Offline A06 approval, provenance, grain and embedding-budget regressions."""
import json,math,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import test_stage3 as stage3fixtures
from ontoweave.discovery_graph import DiscoveryWorkflow
from ontoweave.semantic_models import Concept,Mapping
from ontoweave.publication_plan import compile_publication,approved_input,document_link_contract,DIMENSIONS
from ontoweave.publication_embeddings import EmbeddingBudget
from ontoweave.ontology_publisher import OntologyPublisher
from ontoweave.publication_graph import GraphPublisher
from ontoweave.repository import connect


class FakeEmbeddingClient:
    def __init__(self,mode='valid'):
        self.mode=mode;self.calls=0;self.embeddings=self
    def create(self,**kwargs):
        self.calls+=1
        if self.mode=='transport':raise RuntimeError('Fake failure without credential output')
        return SimpleNamespace(model=kwargs['model'],usage=SimpleNamespace(total_tokens=10),data=[SimpleNamespace(index=i,embedding=[1.0]+[0.0]*(DIMENSIONS-1 if self.mode!='dimensions' else 2)) for i,_ in enumerate(kwargs['input'])])


class Stage4Tests(unittest.TestCase):
    setUp=stage3fixtures.Stage3Tests.setUp
    branches=stage3fixtures.Stage3Tests.branches

    def fixture(self,approve=True,modify=None):
        def semantic(context):
            plan=stage3fixtures.test_plan(context);plan.entity_associations=[]
            alias,entry=next((a,e) for a,e in context.candidates.items() if e['record_id'].startswith('SemanticCandidate:'))
            record=entry['record'];doc=context.asset_alias[record['source_references'][0]]
            tag=next(a for a,e in context.evidence.items() if e['evidence_id']==record['evidence_ids'][0])
            citation=dict(evidence=tag,quote=json.loads(record['definition'])['source_quote'],pointer=None)
            plan.concepts.append(Concept(key='doc',name='Observed document',definition='Synthetic document concept',assets=[doc],citations=[citation],uncertainty='Synthetic only'))
            plan.mappings.append(Mapping(key='doc_heading',concept='doc',property_name='heading',asset=doc,field=None,discovery_candidate=alias,transform='identity_v1',value_type='text',citations=[citation],uncertainty='Synthetic only'))
            if modify:modify(plan,context)
            return plan
        flow=DiscoveryWorkflow(self.root,branch_runner=self.branches,semantic_runner=semantic);thread='stage4_fixture';flow.start(thread)
        for _ in range(3):
            packet=flow.store.proposal(thread);replacement=packet['plan'].model_dump();replacement['concepts'][0]['definition']+=' revised'
            d=flow.store.submit_decision(thread,packet['version'],packet['content_hash'],'correct','Synthetic Stage4 test reviewer',replacement);flow.resume(thread,d)
        if approve:
            packet=flow.store.proposal(thread);d=flow.store.submit_decision(thread,4,packet['content_hash'],'approve','Synthetic Stage4 test reviewer');flow.resume(thread,d)
        return flow,thread

    def test_only_exact_persisted_approved_version_is_accepted(self):
        flow,thread=self.fixture(False)
        with self.assertRaises(ValueError):compile_publication(self.root,thread)
        with self.assertRaises(ValueError):approved_input(self.root,thread,3)
        p=flow.store.proposal(thread);d=flow.store.submit_decision(thread,4,p['content_hash'],'approve','Synthetic test reviewer');flow.resume(thread,d)
        material=compile_publication(self.root,thread)
        self.assertEqual(material['ontology']['proposal_hash'],p['content_hash'])
        self.assertEqual(material['ontology']['approval']['decision_id'],d)
        with connect(self.root/'runtime/registries.sqlite3') as db:db.execute("UPDATE trusted_semantics SET status='needs_review'")
        with self.assertRaises(ValueError):compile_publication(self.root,thread)

    def test_compilation_preserves_record_namespaces_evidence_and_page_chunks(self):
        flow,thread=self.fixture();material=compile_publication(self.root,thread)
        self.assertEqual(material,compile_publication(self.root,thread))
        entities=[n for n in material['nodes'] if n['kind']=='Entity']
        self.assertEqual(len(entities),5)  # Two actual SQL rows, two CSV rows and one mapped document.
        self.assertEqual(len({n['id'] for n in entities}),5)
        self.assertTrue(all(n['props']['identity_status']=='source_record_only' for n in entities))
        ids={n['id'] for n in material['nodes']}
        self.assertTrue(all(e['start'] in ids and e['end'] in ids for e in material['edges']))
        evidence={n['id']:json.loads(n['props']['content_json']) for n in material['nodes'] if n['kind']=='Evidence'}
        self.assertTrue(material['chunks'])
        for chunk in material['chunks']:
            self.assertEqual(chunk['text'],evidence[chunk['evidence_id']]['text'][chunk['start']:chunk['end']]);self.assertEqual(chunk['page'],1)
        links=[e for e in material['edges'] if e['props']['kind']=='INSTANCE_RELATION']
        self.assertEqual(len(links),2)
        self.assertFalse(any(e['props']['kind']=='INSTANCE_RELATION' and any(n['kind']=='Entity' and n['id']==e['start'] and n['props']['concept_key']=='doc' for n in entities) for e in material['edges']))

    def test_changed_source_fails_before_graph_or_embedding_calls(self):
        flow,thread=self.fixture();path=self.root/'data/sources/S02_revenue_cycle/items.csv';path.write_text('id,value\nA,changed\n',encoding='utf-8')
        graph=SimpleNamespace(active=lambda:self.fail('Graph must not be contacted'))
        with self.assertRaises(ValueError):OntologyPublisher(self.root,graph=graph,client=FakeEmbeddingClient()).publish(thread)

    def test_document_contract_has_no_approval_and_cannot_enable_publication(self):
        flow,thread=self.fixture();concept=flow.store.proposal(thread)['plan'].concepts[0].key
        contract=document_link_contract(self.root,thread,concept)
        self.assertIsNone(contract['approval_id']);self.assertEqual(contract['status'],'review_required_not_authorized')
        with self.assertRaises(ValueError):document_link_contract(self.root,thread,'not_a_concept')
        material=compile_publication(self.root,thread)
        self.assertIn('Deferred',material['ontology']['document_link_status'])

    def test_embedding_usage_cache_and_dimensions(self):
        budget=EmbeddingBudget(self.root);client=FakeEmbeddingClient()
        vectors=budget.embed(['actual synthetic text','actual synthetic text'],'test_version',client)
        self.assertEqual(client.calls,1);self.assertEqual(len(vectors[0]),DIMENSIONS)
        self.assertEqual(budget.embed(['actual synthetic text'],'second_version',client),[vectors[0]])
        self.assertEqual(client.calls,1);self.assertEqual(budget.totals()['input_tokens'],10)
        with self.assertRaises(ValueError):budget.validate([math.nan]*DIMENSIONS)
        with self.assertRaises(ValueError):budget.validate([0.0]*DIMENSIONS)
        with self.assertRaises(ValueError):budget.embed(['bad dimension'],'test_version',FakeEmbeddingClient('dimensions'))

    def test_graph_validation_rejects_duplicate_ids_and_cross_version_endpoints(self):
        graph=GraphPublisher.__new__(GraphPublisher);graph.app='Synthetic graph test'
        material=dict(ontology=dict(version='test-version',approval=dict(decision_id='synthetic-review'),snapshot_id='synthetic-snapshot'),
            nodes=[dict(id='record',kind='Entity',props=dict(kind='Entity'))],edges=[dict(id='edge',start='record',end='record',props=dict(kind='SUPPORTED_BY'))])
        nodes,edges,_=graph.payloads(material,{})
        node_rows=[dict(id=n['id'],props=n['props']) for n in nodes]
        edge_rows=[dict(id=e['id'],start=e['start'],end=e['end'],props=e['props'],start_app=graph.app,end_app=graph.app,start_version='test-version',end_version='test-version') for e in edges]
        class Transaction:
            def run(self,query,**kwargs):return node_rows if 'properties(n)' in query else edge_rows
        self.assertTrue(graph._validate(Transaction(),material,{})['manifest_match'])
        edge_rows.append(dict(edge_rows[0]))
        with self.assertRaises(ValueError):graph._validate(Transaction(),material,{})
        edge_rows.pop();edge_rows[0]['end_version']='other-version'
        with self.assertRaisesRegex(ValueError,'version boundary'):graph._validate(Transaction(),material,{})

    def test_embedding_budget_and_unknown_charge_fail_closed(self):
        client=FakeEmbeddingClient();tiny=EmbeddingBudget(self.root,target='0.000000001')
        with self.assertRaises(ValueError):tiny.embed(['bounded input'],'test',client)
        self.assertEqual(client.calls,0)
        budget=EmbeddingBudget(self.root)
        with self.assertRaises(ValueError):budget.embed(['transport unknown'],'test',FakeEmbeddingClient('transport'))
        with self.assertRaises(ValueError):budget.embed(['another call'],'test',client)
        self.assertEqual(client.calls,0);self.assertEqual(budget.totals()['unresolved'],1)

    def test_versioned_artifact_tampering_is_rejected(self):
        flow,thread=self.fixture();publisher=OntologyPublisher(self.root);m=publisher.prepare(thread)
        path=self.root/'runtime/ontologies'/(m['ontology']['version'].split(':')[1]+'.json')
        path.write_text('{}',encoding='utf-8')
        with self.assertRaises(ValueError):publisher.prepare(thread)

    def test_checkpoint_does_not_publish_automatically_after_approval(self):
        flow,thread=self.fixture();state=flow.status(thread)
        self.assertEqual(state['state']['review_status'],'Approved');self.assertFalse(state['next'])
        self.assertIsNone(state['state']['graph_version'])

    def test_missing_decimal_values_remain_unknown_and_source_rows_stay_distinct(self):
        with connect(self.root/'data/sources/S01_clinical/clinical_system.db') as db:
            db.execute("UPDATE items SET value=NULL WHERE id='A'");db.execute("UPDATE items SET value='12.30' WHERE id='B'")
        def modify(plan,context):
            base=plan.mappings[0]
            plan.mappings.append(Mapping(key='amount',concept=base.concept,property_name='measured_amount',asset=base.asset,field='value',
                discovery_candidate=None,transform='decimal_us_v1',value_type='decimal',citations=base.citations,uncertainty='Synthetic numeric observation'))
        flow,thread=self.fixture(modify=modify);material=compile_publication(self.root,thread)
        entities=[n for n in material['nodes'] if n['kind']=='Entity' and 'measured_amount' in json.loads(n['props']['values_json'])]
        self.assertEqual(len(entities),2)
        self.assertEqual({json.loads(n['props']['values_json'])['measured_amount'] for n in entities},{None,'12.30'})
        unknown=next(n for n in entities if json.loads(n['props']['values_json'])['measured_amount'] is None)
        self.assertIn('measured_amount',unknown['props']['unknown_fields'])
        self.assertIsNone(json.loads(unknown['props']['raw_values_json'])['value'])

    def test_failure_before_activation_preserves_previous_graph_and_logs_failure(self):
        flow,thread=self.fixture()
        material=compile_publication(self.root,thread)
        class Graph:
            current='existing_success'
            def active(self):return self.current
            def preflight(self,version):return dict(index='synthetic_index')
            def stage(self,*args):pass
            def validate(self,*args):return dict(nodes=len(material['nodes']),relationships=len(material['edges']))
            def retrieve(self,*args,**kwargs):return [dict(id=material['chunks'][0]['id'],evidence_id=material['chunks'][0]['evidence_id'])]
            def activate(self,*args):self.current='should_not_activate'
        graph=Graph();publisher=OntologyPublisher(self.root,graph=graph,client=FakeEmbeddingClient())
        def fault():raise RuntimeError('Synthetic pre-activation failure')
        with self.assertRaises(RuntimeError):publisher.publish(thread,before_activation=fault)
        self.assertEqual(graph.current,'existing_success')
        with connect(publisher.path) as db:self.assertEqual(db.execute('SELECT status FROM publication_builds').fetchone()[0],'Failed')


if __name__=='__main__':unittest.main()
