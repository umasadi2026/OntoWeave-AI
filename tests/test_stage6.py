"""Stage 6 thin-adapter and Streamlit tests; mutating controls use isolated fixtures."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
from ontoweave.ui_service import UIService,selected_plan,GROUPS
import test_stage3 as fixtures

ROOT=Path(__file__).resolve().parents[1]


def button(app,label):return next(b for b in app.button if b.label==label)


class UIReadTests(unittest.TestCase):
    def app(self,page=None):
        app=AppTest.from_file(ROOT/'app.py',default_timeout=40)
        if page:app.session_state['workspace']=page;app.session_state['nav']=page
        return app.run()
    def test_static_landing_has_no_backend_dependency(self):
        with patch('ontoweave.ui_service.UIService.active',side_effect=AssertionError('No startup DB call')),patch('ontoweave.ui_service.UIService.source_overview',side_effect=AssertionError('No startup source access')):
            app=self.app();self.assertFalse(app.exception);self.assertEqual([b.label for b in app.button],['Explore →']);self.assertEqual(len(app.sidebar.radio),0)
    def test_explore_five_workspaces_and_home(self):
        app=self.app();button(app,'Explore →').click().run();self.assertEqual(len(app.sidebar.radio[0].options),5)
        self.assertTrue(app.metric);button(app,'OntoWeave AI').click().run();self.assertEqual([b.label for b in app.button],['Explore →'])
    def test_actual_sources_counts_and_allowlisted_previews(self):
        s=UIService(ROOT);data=s.source_overview()
        self.assertEqual(data['structured_rows'],sum(a['rows'] or 0 for a in data['assets']))
        self.assertTrue(s.preview('S01',next(a['name'] for a in data['assets'] if a['source']=='S01'))['sample'])
        self.assertTrue(s.preview('S02',next(a['name'] for a in data['assets'] if a['source']=='S02'))['rows'])
        self.assertTrue(s.preview('S03',next(a['name'] for a in data['assets'] if a['source']=='S03'))['image'])
        with self.assertRaises(ValueError):s.evidence_preview(dict(path='.env'))
    def test_all_workspaces_render_real_persisted_data_without_paid_calls(self):
        with patch('ontoweave.graphrag_graph.QuestionWorkflow.ask',side_effect=AssertionError('No call on render')),patch('ontoweave.discovery_graph.DiscoveryWorkflow.start',side_effect=AssertionError('No discovery on render')):
            for page in ['Source Ecosystem','Agent Discovery Center','Ontology Studio','Knowledge Graph Explorer','Ask Enterprise AI']:
                app=self.app(page);self.assertFalse(app.exception,page);self.assertFalse(app.error,page)
                app.run();self.assertFalse(app.exception,page+' refresh')
    def test_discovery_click_only_opens_confirmation(self):
        with patch.object(UIService,'start_discovery',side_effect=AssertionError('No execution without confirmation')):
            app=self.app('Source Ecosystem');button(app,'Run Discovery').click().run();self.assertFalse(app.exception)
            button(app,'Confirm & Run Discovery').click().run();self.assertTrue(app.warning);self.assertFalse(app.exception)
    def test_actual_graph_neighborhood_is_bounded_and_active_scoped(self):
        svc=UIService(ROOT);active=svc.active();o=active['ontology'];concepts=[c['key'] for c in o['concepts']]
        rows=svc.graph_entities(active['version'],concepts,['S01','S02','S03'],limit=12)
        self.assertLessEqual(len(rows),12);self.assertTrue(all(r['props']['version']==active['version'] for r in rows))
        from ontoweave.ui_pages import semantic_model
        _,roles=semantic_model(active)
        neighbors=svc.neighbors(active['version'],rows[0]['id'],concepts,['S01','S02','S03'],[r['id'] for r in roles]);self.assertLessEqual(len(neighbors),16)
        with self.assertRaises(ValueError):svc.graph_entities('publication:'+'0'*64,concepts,['S01'])
    def test_component_selection_callback_synchronizes_provenance_inspector(self):
        active=UIService(ROOT).active();o=active['ontology'];target=o['registry_bindings'][o['concepts'][-1]['key']]['stable_id']
        event=dict(action='inspect_node',data=dict(target_id=target,target_group='nodes'),timestamp=12345)
        with patch('st_link_analysis.st_link_analysis',return_value=event):
            app=self.app('Knowledge Graph Explorer');self.assertFalse(app.exception);self.assertEqual(app.session_state['graph_inspect'],target)
            app.run();self.assertFalse(app.exception);self.assertEqual(app.session_state['graph_inspect'],target)
    def test_active_document_contract_and_already_published_guard(self):
        svc=UIService(ROOT);contract=svc.document_contract();self.assertTrue(contract['approval']);self.assertTrue(contract['receipt'])
        thread=svc.active()['ontology']['thread_id'];ready=svc.document_readiness(thread)
        self.assertFalse(ready['ready'])
        with self.assertRaises(ValueError):svc.publish_document_links(thread,ready,'Synthetic reviewer',True,'not-executed')
        self.assertFalse(svc.publication_readiness(thread)['ready'])


class UIActionTests(unittest.TestCase):
    setUp=fixtures.Stage3Tests.setUp
    branches=fixtures.Stage3Tests.branches
    semantic=fixtures.Stage3Tests.semantic
    workflow=fixtures.Stage3Tests.workflow
    def test_selection_preserves_evidence_and_defers_dependents(self):
        flow=self.workflow();flow.start('ui_selection');packet=flow.store.proposal('ui_selection');p=packet['plan'].model_dump()
        allkeys={i['key'] for g in GROUPS for i in p[g]};replacement,reasons=selected_plan(p,allkeys-{'link'})
        self.assertIn('rule',reasons);self.assertEqual(replacement['mappings'],p['mappings']);self.assertEqual(replacement['concepts'],p['concepts'])
        with self.assertRaises(ValueError):selected_plan(p,allkeys,{p['concepts'][0]['key']:{'citations':[]}})
    def test_correction_then_exact_human_approval_never_publishes(self):
        flow=self.workflow();flow.start('ui_review');svc=UIService(self.root);p=svc.proposal('ui_review')
        keys={i['key'] for g in GROUPS for i in p['plan'][g]};item=p['plan']['concepts'][0]
        corrected=svc.review_continue('ui_review',p['version'],p['content_hash'],keys,{item['key']:{'definition':item['definition']+' Reviewed synthetic wording.'}},'Synthetic UI reviewer')
        self.assertEqual(corrected['version'],p['version']+1);self.assertNotEqual(corrected['content_hash'],p['content_hash'])
        with self.assertRaises(ValueError):svc.decide('ui_review',p['version'],p['content_hash'],'Synthetic UI reviewer','approve',True)
        with self.assertRaises(ValueError):svc.decide('ui_review',corrected['version'],corrected['content_hash'],'Synthetic UI reviewer','approve',False)
        with patch('ontoweave.ontology_publisher.OntologyPublisher.publish',side_effect=AssertionError('Approval must not publish')):
            out=svc.decide('ui_review',corrected['version'],corrected['content_hash'],'Synthetic UI reviewer','approve',True)
        self.assertEqual(out['state']['review_status'],'Approved');self.assertFalse(out['state'].get('publication_requested'))
        self.assertEqual(len(svc.decisions('ui_review')),2);self.assertFalse(svc.publication_readiness('ui_review')['ready'])
    def test_whole_version_rejection_preserves_history(self):
        flow=self.workflow();flow.start('ui_reject');svc=UIService(self.root);p=svc.proposal('ui_reject')
        out=svc.decide('ui_reject',p['version'],p['content_hash'],'Synthetic UI reviewer','reject',True)
        self.assertEqual(out['state']['review_status'],'Rejected');self.assertEqual(svc.decisions('ui_reject')[0]['action'],'reject')
    def test_ui_confirm_and_approve_isolated_fixture(self):
        flow=self.workflow();flow.start('ui_streamlit');svc=UIService(self.root)
        with patch('ontoweave.ui_pages.service',return_value=svc):
            app=AppTest.from_file(ROOT/'app.py',default_timeout=40);app.session_state['workspace']='Ontology Studio';app.session_state['nav']='Ontology Studio';app.session_state['studio_mode']='Human review';app.run()
            self.assertFalse(app.exception)
            next(t for t in app.text_input if t.label=='Reviewer identity').input('Synthetic UI reviewer').run()
            button(app,'Review & Continue →').click().run();self.assertFalse(app.exception)
            approve=button(app,'Approve Knowledge');self.assertTrue(approve.disabled)
            next(c for c in app.checkbox if c.label.startswith('I reviewed the included')).check().run()
            button(app,'Approve Knowledge').click().run();self.assertFalse(app.exception)
            self.assertEqual(svc.decisions('ui_streamlit')[0]['action'],'approve')
    def test_click_tokens_prevent_duplicate_execution(self):
        svc=UIService(self.root)
        with svc.action('synthetic','same-token'):
            with self.assertRaises(ValueError):
                with svc.action('synthetic','other-token'):pass
        with self.assertRaises(ValueError):
            with svc.action('synthetic','same-token'):pass
    def test_mutating_controls_require_explicit_confirmation(self):
        svc=UIService(self.root)
        with self.assertRaises(ValueError):svc.ask('Synthetic question',False,'not-run')
        with self.assertRaises(ValueError):svc.start_discovery(False,'not-run')
        with self.assertRaises(ValueError):svc.publish('not-run',{'ready':True},False,'not-run')
        with self.assertRaises(ValueError):svc.resume_discovery('not-run',False,'not-run')
        with self.assertRaises(ValueError):svc.resume_question('not-run',False,'not-run')
    def test_publication_adapter_delegates_only_after_exact_guarded_readiness(self):
        svc=UIService(self.root);ready=dict(ready=True,version=4,hash='synthetic-reviewed-hash',previous='synthetic-previous')
        with patch.object(svc,'publication_readiness',return_value=ready),patch('ontoweave.ontology_publisher.OntologyPublisher') as publisher:
            publisher.return_value.publish.return_value=dict(status='Completed',version='synthetic-new')
            result=svc.publish('isolated-synthetic-thread',ready,True,'synthetic-publish')
            self.assertEqual(result['status'],'Completed');publisher.return_value.publish.assert_called_once_with('isolated-synthetic-thread')
            with self.assertRaises(RuntimeError):publisher.call_args.kwargs['client'].embeddings.create()
        with patch.object(svc,'publication_readiness',return_value=dict(ready=False)),patch('ontoweave.ontology_publisher.OntologyPublisher') as publisher:
            with self.assertRaises(ValueError):svc.publish('isolated-synthetic-thread',ready,True,'synthetic-stale-publish')
            publisher.assert_not_called()
    def test_confirmed_new_run_delegates_once_to_existing_workflow(self):
        flow=self.workflow();svc=UIService(self.root)
        with patch('ontoweave.discovery_graph.DiscoveryWorkflow',return_value=flow):
            result=svc.start_discovery(True,'synthetic-start')
            self.assertEqual(result['state']['review_status'],'Review Required')
            self.assertTrue(result['interrupts']);self.assertLessEqual(flow.budget.target,__import__('decimal').Decimal('0.20'))
            with self.assertRaises(ValueError):svc.start_discovery(True,'synthetic-start')


class UIQuestionTests(unittest.TestCase):
    def test_question_submit_persists_and_reruns_do_not_repeat(self):
        from test_stage5 import FakeGraph,FakeModel,FakeKnowledge
        from ontoweave.graphrag_graph import QuestionWorkflow as RealWorkflow
        class Knowledge(FakeKnowledge):
            def __init__(self,*a):
                super().__init__(*a);self.ontology['exceptions']=[dict(status='quarantined',content=dict(description='Synthetic conflict'))]
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);svc=UIService(root)
            def factory(root,**kwargs):return RealWorkflow(root,model=FakeModel(),graph=FakeGraph(),knowledge_factory=Knowledge,**kwargs)
            factory(root).ask('Prior synthetic question')
            with patch('ontoweave.ui_pages.service',return_value=svc),patch.object(svc,'active',return_value={'version':'synthetic-approved-version'}),patch('ontoweave.graphrag_graph.QuestionWorkflow',side_effect=factory) as workflow:
                app=AppTest.from_file(ROOT/'app.py',default_timeout=40);app.session_state['workspace']='Ask Enterprise AI';app.session_state['nav']='Ask Enterprise AI';app.run()
                self.assertFalse(app.exception)
                # Form edits are local until a single submit, just as in the real browser.
                next(t for t in app.text_area if t.label=='Ask a business question').input('New synthetic source-grain question')
                next(c for c in app.checkbox if c.label=='I authorize this question and its bounded API budget.').check()
                button(app,'Send').click().run();self.assertFalse(app.exception);self.assertFalse(app.error)
                self.assertEqual(workflow.call_count,1);self.assertEqual(len(svc.question_history()),2)
                app.run();self.assertEqual(workflow.call_count,1)


if __name__=='__main__':unittest.main()
