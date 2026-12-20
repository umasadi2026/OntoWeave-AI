"""Offline enterprise presentation checks over real saved data, never a live workflow."""
import json
import unittest
from pathlib import Path
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
from test_stage6_polish import SavedGraphService, ROOT


class EnterpriseExperienceTests(unittest.TestCase):
    def setUp(self):
        self.svc = SavedGraphService()
        self.patches = [
            patch('ontoweave.ui_pages.service', return_value=self.svc),
            patch('ontoweave.graphrag_graph.live_model', side_effect=AssertionError('No model call on render')),
            patch('ontoweave.qa_retrieval.ReadGraph', side_effect=AssertionError('Offline saved publication only')),
            patch('st_link_analysis.st_link_analysis', return_value=None),
        ]
        for item in self.patches:
            item.start()
            self.addCleanup(item.stop)

    def app(self, page='Landing'):
        app = AppTest.from_file(ROOT/'app.py', default_timeout=45)
        if page != 'Landing':
            app.session_state['workspace'] = page
            app.session_state['nav'] = page
        app.run()
        self.assertFalse(app.exception)
        return app

    def markup(self, app):
        return '\n'.join(item.value for item in app.markdown)

    def test_landing_is_static_and_explore_keeps_real_navigation(self):
        with patch('ontoweave.ui_pages.service', side_effect=AssertionError('Landing must be independent')):
            app = self.app()
        markup = self.markup(app)
        self.assertIn('Discover.<br>Understand.<br>', markup)
        self.assertIn('Connect.</span>', markup)
        self.assertIn('ow-pillar-grid', markup)
        next(button for button in app.button if button.label.startswith('Explore')).click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state['workspace'], 'Source Ecosystem')

    def test_all_five_workspaces_render_and_refresh_without_execution(self):
        for page in ('Source Ecosystem', 'Agent Discovery Center', 'Ontology Studio',
                     'Knowledge Graph Explorer', 'Ask Enterprise AI'):
            with self.subTest(page=page):
                app = self.app(page)
                self.assertEqual(app.title[0].value, page)
                app.run()
                self.assertFalse(app.exception)
                self.assertIn('Enterprise workspace', self.markup(app))

    def test_source_cards_and_metrics_come_from_registered_inventory(self):
        data = self.svc.source_overview()
        app = self.app('Source Ecosystem')
        observed = {m.label: m.value for m in app.metric}
        self.assertEqual(observed['Registered systems'], str(len(data['registered'])))
        self.assertEqual(observed['Structured records'], str(data['structured_rows']))
        for source in data['registered']:
            self.assertIn(source, self.markup(app))
        picker = next(w for w in app.segmented_control if w.label == 'Source system')
        picker.set_value('S03').run()
        self.assertFalse(app.exception)
        self.assertTrue(any(w.label == 'Document page' for w in app.number_input))
        self.assertTrue(any('Original PDF documents' in m.value for m in app.markdown))

    def test_saved_output_status_and_limitations_are_visible_without_reinterpretation(self):
        history = self.svc.question_history()
        completed = [q for q in history if q['status'] == 'Completed']
        self.assertTrue(completed)
        financial = next(q for q in completed if self.svc.question(q['question_id']).get('calculations'))
        answer = self.svc.question(financial['question_id'])
        app = self.app('Ask Enterprise AI')
        next(w for w in app.selectbox if w.label == 'Stored question history').set_value(financial['question_id']).run()
        self.assertFalse(app.exception)
        self.assertIn('Saved execution / '+answer['status'], self.markup(app))
        self.assertIn('Source citations do not by themselves establish', self.markup(app))
        self.assertTrue(any(w.label == 'Scope and all limitations' for w in app.expander))
        self.assertTrue(any(w.label == 'Execution details' for w in app.expander))
        self.assertTrue(any(w.label == 'I authorize this question and its bounded API budget.' for w in app.checkbox))
        self.assertTrue(any(w.label == 'Send' for w in app.button))
        self.assertEqual(self.svc.question(financial['question_id']), answer)

    def test_governance_and_history_remain_explicit(self):
        app = self.app('Ontology Studio')
        self.assertIn('Human governance', self.markup(app))
        self.assertIn('separate decisions', self.markup(app))
        next(w for w in app.segmented_control if w.label == 'Studio view').set_value('Human review').run()
        self.assertFalse(app.exception)
        self.assertTrue(any(w.label == 'Studio view' for w in app.segmented_control))
        app = self.app('Agent Discovery Center')
        markup = self.markup(app)
        self.assertIn('not live activity', markup)
        self.assertIn('Three parallel discovery branches', markup)
        self.assertIn('Separate on-demand query workflow', markup)

    def test_owned_html_escapes_dynamic_text_and_uses_no_remote_assets(self):
        app = AppTest.from_string('''
from ontoweave.ui_style import context_banner,source_card,style
style()
context_banner('<script>bad()</script>','<img src=x onerror=bad()>')
source_card('S01','<script>bad()</script>','<img src=x>','safe','1 table','source data')
''').run()
        self.assertFalse(app.exception)
        markup = self.markup(app)
        self.assertNotIn('<script>', markup)
        self.assertNotIn('<img src=x', markup)
        self.assertIn('&lt;script&gt;', markup)
        self.assertNotIn('@import', markup)
        self.assertNotIn('url(https:', markup)
        asset = (ROOT/'assets/ecosystem.svg').read_text(encoding='utf-8')
        self.assertIn('Illustration:', asset)
        self.assertNotIn('<script', asset)
        self.assertNotIn('<image', asset)


if __name__ == '__main__':
    unittest.main()
