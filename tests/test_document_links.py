"""Offline guarded-link regressions; never writes the production graph or calls an LLM."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from ontoweave import document_links as links
from ontoweave.publication_plan import approved_input

ROOT=Path(__file__).resolve().parents[1]
THREAD='wf-stage3-live-review'


class DocumentLinkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.contract=json.loads((ROOT/'runtime/eob_claim_link_contract_v2.json').read_text(encoding='utf-8'))
        cls.hash=cls.contract['contract_hash']
        cls.material,cls.vectors,cls.manifest=links.prepare(ROOT,THREAD,cls.hash)

    def test_exact_hash(self):
        with self.assertRaises(ValueError):links.load_contract(ROOT,'wrong')

    def test_dry_run_grain_and_provenance(self):
        base=links.compile_publication(ROOT,THREAD)
        self.assertEqual(base['nodes'],[n for n in self.material['nodes'] if n['id'] in {v['id'] for v in base['nodes']}])
        self.assertEqual(len(self.material['edges'])-len(base['edges']),10)
        self.assertEqual(len(self.material['nodes'])-len(base['nodes']),1)
        self.assertEqual(self.material['ontology']['exceptions'],base['ontology']['exceptions'])
        self.assertEqual(self.material['ontology']['financial_policy'],base['ontology']['financial_policy'])
        for e in self.material['edges']:
            if e['props']['kind']=='DOCUMENT_CLAIM_ASSOCIATION':
                self.assertFalse(e['props']['cash_receipt']);self.assertFalse(e['props']['identity_merge'])
                self.assertEqual(len(e['props']['evidence_ids']),2)

    def test_idempotent_manifest(self):
        self.assertEqual(links.prepare(ROOT,THREAD,self.hash)[2],self.manifest)

    def reject_changed(self,mutate):
        c=copy.deepcopy(self.contract);mutate(c)
        with patch.object(links,'load_contract',return_value=c):
            with self.assertRaises((ValueError,KeyError)):links.prepare(ROOT,THREAD,self.hash)

    def test_duplicate_document_quarantined(self):
        self.reject_changed(lambda c:c['candidates'].append(copy.deepcopy(c['candidates'][0])))

    def test_wrong_claim_rejected(self):
        self.reject_changed(lambda c:c['candidates'][0].update(observed_claim_reference='no such reference'))

    def test_fabricated_quote_rejected(self):
        self.reject_changed(lambda c:c['candidates'][0].update(verbatim_claim_quote='fabricated'))

    def test_wrong_endpoint_rejected(self):
        self.reject_changed(lambda c:c['candidates'][0].update(claim_source_record_id='wrong'))

    def test_missing_citations_rejected(self):
        self.reject_changed(lambda c:c['candidates'][0].update(page_evidence_ids=[]))

    def test_snapshot_changed_rejected(self):
        self.reject_changed(lambda c:c.update(source_snapshot_id='changed'))

    def test_source_bytes_changed_rejected(self):
        with patch.object(links,'fingerprint',return_value='changed'):
            with self.assertRaises(ValueError):links.prepare(ROOT,THREAD,self.hash)

    def test_cache_miss_fails_without_client(self):
        real=links.sqlite3.connect
        class MissingCache:
            def execute(self,*args):return self
            def fetchone(self):return None
            def close(self):pass
        def connect(path,*args,**kwargs):
            if 'stage4_usage' in str(path):return MissingCache()
            return real(path,*args,**kwargs)
        with patch.object(links.sqlite3,'connect',side_effect=connect):
            with self.assertRaisesRegex(ValueError,'API calls forbidden'):links.prepare(ROOT,THREAD,self.hash)

    def test_edited_approval_not_authoritative(self):
        approval=json.loads(links.approval_path(ROOT).read_text())
        approval['reviewer']='Changed'
        with self.assertRaises(ValueError):links.verify_decision(ROOT,approval)

    def test_no_authorization_no_graph_creation(self):
        with tempfile.TemporaryDirectory() as d,patch.object(links,'GraphPublisher') as graph:
            with self.assertRaises(FileNotFoundError):links.execute(Path(d),THREAD,self.hash,self.manifest['manifest_hash'])
            graph.assert_not_called()

    def simulate_execution(self,fail=False,wrong_manifest=False):
        material,vectors,manifest=self.material,self.vectors,self.manifest
        class FakeGraph:
            activated=False
            def active(self):return manifest['base_version']
            def preflight(self,v):pass
            def stage(self,m,v):pass
            def validate(self,m,v):
                if fail:raise ValueError('Integrity failure')
            def retrieve(self,*a,**k):return [dict(id=material['chunks'][0]['id'])]
            def activate(self,*a):self.activated=True
        graph=FakeGraph()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'runtime').mkdir()
            auth=dict(action='execute',reviewer='Synthetic test reviewer',manifest_hash=manifest['manifest_hash'],decision_id='test-only')
            (root/'runtime/document_link_execution_authorization.json').write_text(json.dumps(auth))
            links.record_decision(root,auth)
            with patch.object(links,'prepare',return_value=(material,vectors,manifest)):
                if fail or wrong_manifest:
                    with self.assertRaises(ValueError):links.execute(root,THREAD,self.hash,'wrong' if wrong_manifest else manifest['manifest_hash'],graph=graph)
                    self.assertFalse(graph.activated)
                else:
                    links.execute(root,THREAD,self.hash,manifest['manifest_hash'],graph=graph);self.assertTrue(graph.activated)

    def test_guarded_execution(self):self.simulate_execution()
    def test_failed_validation_preserves_active(self):self.simulate_execution(fail=True)
    def test_unreviewed_manifest_rejected(self):self.simulate_execution(wrong_manifest=True)


if __name__=='__main__':unittest.main()
