"""Explicit real Neo4j tests. Run directly; default offline discovery never collects this file."""
import argparse,json,sqlite3,sys,tempfile,unittest,zipfile
from pathlib import Path
from uuid import uuid4
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ontoweave.publication_graph import GraphPublisher
from ontoweave.ontology_publisher import OntologyPublisher
from ontoweave.publication_plan import compile_publication
from ontoweave.publication_embeddings import EmbeddingBudget

ROOT=Path(__file__).resolve().parents[1]
THREAD=None


class CacheOnlyClient:
    def __init__(self):self.embeddings=self;self.calls=0
    def create(self,**kwargs):
        self.calls+=1;raise AssertionError('Integration replay must use already-paid cached real embeddings')


class Neo4jStage4Integration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory(prefix='ontoweave_stage4_integration_');cls.root=Path(cls.temp.name)
        with zipfile.ZipFile(ROOT/'Project_Documentation/Data_Foundation/SemantiQ_Weave_Pilot_v1.0_Runtime_Sources.zip') as archive:
            for e in archive.infolist():
                if e.filename.startswith('data/sources/') and not e.is_dir():
                    p=cls.root/e.filename;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(archive.read(e))
        (cls.root/'runtime').mkdir()
        for name in ('metadata.sqlite3','registries.sqlite3','stage4_usage.sqlite3'):
            with sqlite3.connect(ROOT/'runtime'/name) as src,sqlite3.connect(cls.root/'runtime'/name) as dst:src.backup(dst)
        cls.app='OntoWeave AI Stage4 Integration '+uuid4().hex
        cls.graph=GraphPublisher(ROOT,app=cls.app);cls.client=CacheOnlyClient();cls.material=compile_publication(cls.root,THREAD)
        cls.versions={cls.material['ontology']['version']};cls.sentinel=uuid4().hex
        with cls.graph.driver.session(database=cls.graph.database) as session:
            cls.production_active=session.run('MATCH (c:OWControl {name:$app}) RETURN c.active_version AS v',app='OntoWeave AI').single()['v']
            session.run('CREATE (:OWStage4TestSentinel {test_id:$id})',id=cls.sentinel).consume()

    @classmethod
    def tearDownClass(cls):
        with cls.graph.driver.session(database=cls.graph.database) as session:
            actual=session.run('MATCH (c:OWControl {name:$app}) RETURN c.active_version AS v',app='OntoWeave AI').single()['v']
            if actual!=cls.production_active:raise AssertionError('Production active version changed during isolated integration tests')
            # Only uniquely owned test fixtures are removed, never production/unrelated graph data.
            session.run('MATCH (n:OWNode {app:$app}) DETACH DELETE n',app=cls.app).consume()
            session.run('MATCH (n:OWControl {name:$app}) DELETE n',app=cls.app).consume()
            session.run('MATCH (n:OWStage4TestSentinel {test_id:$id}) DELETE n',id=cls.sentinel).consume()
            for version in cls.versions:
                index,_=cls.graph.identity(version);session.run('DROP INDEX '+index+' IF EXISTS').consume()
        cls.graph.close();cls.temp.cleanup()

    def sentinel_intact(self):
        with self.graph.driver.session(database=self.graph.database) as session:
            self.assertEqual(session.run('MATCH (n:OWStage4TestSentinel {test_id:$id}) RETURN count(n) AS n',id=self.sentinel).single()['n'],1)

    def test_01_real_publication_vector_retrieval_and_traceability(self):
        report=OntologyPublisher(self.root,graph=self.graph,client=self.client).publish(THREAD)
        self.assertEqual(report['status'],'Completed');self.assertTrue(report['retrieval']['self_match'])
        self.assertTrue(report['retrieval']['hits']);self.assertTrue(report['integrity']['manifest_match'])
        self.assertEqual(report['integrity']['nodes'],len(self.material['nodes']))
        self.assertEqual(report['integrity']['relationships'],len(self.material['edges']))
        self.assertEqual(self.graph.active(),self.material['ontology']['version']);self.assertEqual(self.client.calls,0)
        expected={r['semantic_id']:r['edges'] for r in self.material['ontology']['relationship_metrics']}
        with self.graph.driver.session(database=self.graph.database) as session:
            actual={r['id']:r['n'] for r in session.run('MATCH ()-[r:OW_LINK {app:$app,version:$version}]->() WHERE r.kind="INSTANCE_RELATION" RETURN r.semantic_id AS id,count(r) AS n',app=self.app,version=self.graph.active())}
            missing=session.run('MATCH (n:OWNode {app:$app,version:$version}) WHERE n.approval_id IS NULL OR n.snapshot_id IS NULL RETURN count(n) AS n',app=self.app,version=self.graph.active()).single()['n']
        self.assertEqual(actual,expected);self.assertEqual(missing,0);self.sentinel_intact()

    def test_02_real_idempotence_no_new_embedding_charge(self):
        budget=EmbeddingBudget(self.root);before=budget.totals()
        first=OntologyPublisher(self.root,graph=self.graph,client=self.client).publish(THREAD)
        second=OntologyPublisher(self.root,graph=self.graph,client=self.client).publish(THREAD)
        self.assertEqual(first['integrity'],second['integrity']);self.assertEqual(before,budget.totals());self.assertEqual(self.client.calls,0);self.sentinel_intact()

    def test_03_real_failure_preserves_active_and_failed_staging_is_not_retrievable(self):
        previous=self.graph.active();publisher=OntologyPublisher(self.root,graph=self.graph,client=self.client,revision='stage4-integration-failure-v1')
        failed=publisher.prepare(THREAD);self.versions.add(failed['ontology']['version'])
        def fault():raise RuntimeError('Controlled integration pre-activation failure')
        with self.assertRaises(RuntimeError):publisher.publish(THREAD,before_activation=fault)
        self.assertEqual(self.graph.active(),previous)
        vectors=EmbeddingBudget(self.root).embed([failed['chunks'][0]['text']],failed['ontology']['version'],self.client)
        with self.assertRaises(ValueError):self.graph.retrieve(failed['ontology']['version'],vectors[0])
        self.sentinel_intact()

    def test_04_real_tampering_is_detected_without_touching_active_version(self):
        material=compile_publication(self.root,THREAD,revision='stage4-integration-failure-v1');version=material['ontology']['version']
        budget=EmbeddingBudget(self.root);vectors={c['id']:v for c,v in zip(material['chunks'],budget.embed([c['text'] for c in material['chunks']],version,self.client))}
        with self.graph.driver.session(database=self.graph.database) as session:
            session.run('MATCH (n:OWNode {app:$app,version:$version,id:$id}) SET n.fingerprint="tampered_test_value"',app=self.app,version=version,id=material['nodes'][0]['id']).consume()
        with self.assertRaises(ValueError):self.graph.validate(material,vectors)
        self.graph.stage(material,vectors)
        self.graph.validate(material,vectors)
        # Duplicate a relationship with an identical ID/properties: dictionary equality alone must not accept it.
        chosen=material['edges'][0];_,expected_edges,_=self.graph.payloads(material,vectors)
        props=next(e['props'] for e in expected_edges if e['id']==chosen['id'])
        with self.graph.driver.session(database=self.graph.database) as session:
            duplicate=session.run('MATCH (a:OWNode {app:$app,version:$version,id:$start}), (b:OWNode {app:$app,version:$version,id:$end}) CREATE (a)-[r:OW_LINK]->(b) SET r=$props RETURN elementId(r) AS id',app=self.app,version=version,start=chosen['start'],end=chosen['end'],props=props).single()['id']
        with self.assertRaises(ValueError):self.graph.validate(material,vectors)
        with self.graph.driver.session(database=self.graph.database) as session:
            session.run('MATCH ()-[r:OW_LINK {app:$app,version:$version}]->() WHERE elementId(r)=$id DELETE r',app=self.app,version=version,id=duplicate).consume()
            session.run('MATCH ()-[r:OW_LINK {app:$app,version:$version,id:$id}]->() DELETE r',app=self.app,version=version,id=chosen['id']).consume()
            session.run('MATCH (a:OWNode {app:$app,version:$version,id:$start}), (b:OWNode {app:$app,version:$active,id:$end}) CREATE (a)-[r:OW_LINK]->(b) SET r=$props',app=self.app,version=version,active=self.graph.active(),start=chosen['start'],end=chosen['end'],props=props).consume()
        with self.assertRaisesRegex(ValueError,'version boundary'):self.graph.validate(material,vectors)
        self.assertNotEqual(self.graph.active(),version);self.sentinel_intact()

    def test_05_separately_authorized_document_links_in_test_namespace_only(self):
        from contextlib import closing
        from ontoweave import document_links as links
        from ontoweave.ontology_publisher import immutable_json
        # Production contract approval is copied; execution authorization exists only in this disposable test root.
        for name in ('eob_claim_link_contract_v2.json','document_link_approval.json'):
            (self.root/'runtime'/name).write_bytes((ROOT/'runtime'/name).read_bytes())
        with closing(sqlite3.connect(ROOT/'runtime/document_link_decisions.sqlite3')) as source,closing(sqlite3.connect(self.root/'runtime/document_link_decisions.sqlite3')) as target:source.backup(target)
        contract=json.loads((self.root/'runtime/eob_claim_link_contract_v2.json').read_text())
        material,vectors,manifest=links.prepare(self.root,THREAD,contract['contract_hash'])
        self.versions.add(manifest['version'])
        with self.assertRaises(FileNotFoundError):links.execute(self.root,THREAD,contract['contract_hash'],manifest['manifest_hash'],graph=self.graph)
        auth=dict(action='execute',reviewer='Synthetic isolated integration reviewer',manifest_hash=manifest['manifest_hash'],decision_id='isolated-test-only')
        immutable_json(self.root/'runtime/document_link_execution_authorization.json',auth);links.record_decision(self.root,auth)
        links.execute(self.root,THREAD,contract['contract_hash'],manifest['manifest_hash'],graph=self.graph)
        links.execute(self.root,THREAD,contract['contract_hash'],manifest['manifest_hash'],graph=self.graph)
        self.assertEqual(self.graph.active(),manifest['version'])
        self.assertEqual(self.graph.validate(material,vectors)['relationships'],len(self.material['edges'])+10)
        with self.graph.driver.session(database=self.graph.database) as session:
            rows=session.run('MATCH (a)-[r:OW_LINK {app:$app,version:$version}]->(b) WHERE r.kind="DOCUMENT_CLAIM_ASSOCIATION" RETURN a.id AS source,b.id AS target,r.contract_approval_id AS approval,r.evidence_ids AS evidence',app=self.app,version=manifest['version']).data()
        self.assertEqual(len(rows),10);self.assertEqual(len({r['source'] for r in rows}),10)
        self.assertTrue(all(r['approval']==manifest['contract_approval_id'] and len(r['evidence'])==2 for r in rows))
        self.assertEqual(self.client.calls,0);self.sentinel_intact()


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--thread',required=True);args=parser.parse_args();THREAD=args.thread
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Neo4jStage4Integration))
    raise SystemExit(not result.wasSuccessful())
