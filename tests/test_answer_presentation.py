"""Offline business-presentation tests: verified artifacts and generic synthetic facts."""
import copy,json,sqlite3,unittest
from pathlib import Path
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
from ontoweave.answer_presentation import present_answer,format_value,source_label

ROOT=Path(__file__).resolve().parents[1]

def fixture():
 citation=dict(evidence_id='ev',locator=dict(kind='pdf_page',path='data/sources/example/report.pdf',page=2),observed_content=dict(text='Outcome: Accepted\nReported amount $1,234.50\nThis statement is not a bill.'))
 a=dict(question='What does the report say?',question_id='qa-fixture',status='Answered',graph_version='v',verification=dict(graph_version_pinned=True,source_fingerprints_valid=True,read_only=True,citations_verified=1),citations={'ev':citation},plan=dict(root_concept='report',filters=[],display_properties=[dict(concept='report',properties=['outcome','amount','report_date'])],mode='structured'),records=[dict(concept='report',entity_id='entity',values=dict(outcome='Accepted',amount='1234.50',report_date='20260102'),evidence_ids=['ev'])],calculations=[],connections=[],document_matches=[],exceptions=[],limitations=[])
 c=dict(concepts=dict(report=dict(name='Statement',properties=dict(outcome=dict(type='text'),amount=dict(type='decimal'),report_date=dict(type='date')))))
 r=dict(version='v',selections=dict(report=[{'id':'entity'}]),documents=[])
 return a,c,r

class PresentationTests(unittest.TestCase):
 def test_report_leads_with_outcome_and_cited_amounts_dates(self):
  a,c,r=fixture();v=present_answer(a,c,r);self.assertIn('Accepted',v['lead']);self.assertIn('[1]',v['lead'])
  f={f['property']:f for f in v['record_groups'][0]['rows'][0]['facts']}
  self.assertEqual(f['amount']['value'],'$1,234.50');self.assertEqual(f['report_date']['value'],'2 Jan 2026');self.assertEqual(v['sources'][0]['label'],'report.pdf, page 2')
 def test_no_mutation_or_fabricated_currency(self):
  a,c,r=fixture();a['citations']['ev']['observed_content']['text']='Amount 1234.50';before=copy.deepcopy((a,c,r));v=present_answer(a,c,r)
  self.assertEqual((a,c,r),before);self.assertEqual(next(f for f in v['record_groups'][0]['rows'][0]['facts'] if f['property']=='amount')['value'],'1,234.50')
 def test_conflicting_symbols_not_assumed(self):
  a,c,r=fixture();a['citations']['ev']['observed_content']['text']+='\nAlternative amount €1,234.50'
  v=present_answer(a,c,r);self.assertEqual(next(f for f in v['record_groups'][0]['rows'][0]['facts'] if f['property']=='amount')['value'],'1,234.50')
 def test_missing_is_unknown_not_zero_or_source_absence(self):
  a,c,r=fixture();a['records'][0]['values']['amount']=None;v=present_answer(a,c,r)
  self.assertIn('Unknown',[f['value'] for f in v['record_groups'][0]['rows'][0]['facts']]);self.assertTrue(any('original source lacks' in note for note in v['notes']))
 def test_ambiguous_date_and_unknown_codes_preserved(self):
  self.assertEqual(format_value('01/02/2026','date'),'01/02/2026');self.assertEqual(format_value('S'),'S')
 def test_counts_never_from_five_row_preview(self):
  a,c,r=fixture();a['citations']['ev']['locator']['kind']='csv_row';a['records'][0]['values']={'outcome':'Accepted'};r['selections']['report']=[dict(id=i) for i in range(100)]
  v=present_answer(a,c,r);self.assertIn('100 matching',v['lead']);self.assertEqual(v['record_groups'][0]['preview'],1)
 def test_calculation_groups_and_precision_not_recomputed(self):
  a,c,r=fixture();a['calculations']=[dict(concept='report',operation='sum',property='amount',value='0.3000',group_by='outcome',group='Accepted',qualification='known values only; incomplete total',rows=2,unknown_values=1,evidence_ids=['ev'])]
  v=present_answer(a,c,r);self.assertEqual(v['metrics'][0]['value'],'0.3000');self.assertIn('Accepted',v['lead']);self.assertTrue(any('grain' in note for note in v['notes']))
 def test_distinct_identifiers_do_not_become_unique_people(self):
  a,c,r=fixture();a['calculations']=[dict(concept='report',operation='count_distinct',property='amount',value='2',group_by=None,group=None,qualification='source records',rows=2,unknown_values=0,evidence_ids=['ev'])]
  self.assertIn('Distinct values',present_answer(a,c,r)['lead']);self.assertNotIn('people',present_answer(a,c,r)['lead'])
 def test_document_uses_original_excerpt_not_missing_preview_outcome(self):
  a,c,r=fixture();a['plan']['mode']='document';a['records'][0]['values']['outcome']=None;a['question']='Is the statement a bill?';a['document_matches']=[dict(evidence_id='ev',text=a['citations']['ev']['observed_content']['text'])]
  v=present_answer(a,c,r);self.assertEqual(v['kind'],'document');self.assertIn('not a bill',v['lead']);self.assertNotIn('Outcome: Unknown',v['lead'])
 def test_modified_document_quote_rejected(self):
  a,c,r=fixture();a['document_matches']=[dict(evidence_id='ev',text='An invented fact')]
  with self.assertRaises(ValueError):present_answer(a,c,r)
 def test_unverified_and_cross_version_results_fail_closed(self):
  a,c,r=fixture();a['verification']['read_only']=False;self.assertEqual(present_answer(a,c,r)['kind'],'unavailable')
  a['verification']['read_only']=True;r['version']='other'
  with self.assertRaises(ValueError):present_answer(a,c,r)
 def test_missing_fact_citation_rejected(self):
  a,c,r=fixture();a['records'][0]['evidence_ids']=['unknown']
  with self.assertRaises(ValueError):present_answer(a,c,r)
 def test_empty_scope_and_unknown_sum_are_explicit(self):
  a,c,r=fixture();a['records']=[];a['citations']={};a['verification']['citations_verified']=0;r['selections']={'report':[]}
  a['calculations']=[dict(concept='report',operation='sum',property='amount',value=None,group_by=None,group=None,qualification='unknown',rows=0,unknown_values=0,evidence_ids=[])]
  v=present_answer(a,c,r);self.assertEqual(v['kind'],'empty');self.assertEqual(v['metrics'][0]['value'],'Unknown')
 def test_planning_failure_and_business_clarification_distinct(self):
  a,c,r=fixture();a['status']='Planning failed';self.assertEqual(present_answer(a,c,r)['kind'],'planning_error')
  a['status']='Needs clarification';a['plan']['clarification']='Which period is intended?';self.assertEqual(present_answer(a,c,r)['lead'],'Which period is intended?')
 def test_only_relevant_open_exceptions_inline(self):
  a,c,r=fixture();a['exceptions']=[dict(status=status,content=dict(description=text,affected=affected)) for status,text,affected in [('open','Relevant conflict',['report']),('resolved','Historical issue',['report']),('open','Other domain',['other'])]]
  notes=present_answer(a,c,r)['notes'];self.assertIn('Relevant conflict',notes);self.assertNotIn('Historical issue',notes);self.assertNotIn('Other domain',notes)
 def test_source_labels_include_actual_physical_locators(self):
  self.assertEqual(source_label(dict(path='x/table.csv',physical_row=9)),'table.csv, row 9');self.assertIn('visits',source_label(dict(path='x/db.sqlite',table='visits',record_key='K')))

 def test_multi_part_document_question_preserves_separate_original_lines(self):
  a,c,r=fixture();text='Patient responsibility $10.00\nThis statement is not a bill.';a['question']='What is patient responsibility and is it a bill?';a['plan']['mode']='document';a['citations']['ev']['observed_content']['text']=text;a['document_matches']=[dict(evidence_id='ev',text=text)]
  v=present_answer(a,c,r);self.assertTrue(any('responsibility' in e['text'] for e in v['excerpts']));self.assertTrue(any('not a bill' in e['text'] for e in v['excerpts']))
  self.assertTrue(all(e['text'] in text for e in v['excerpts']))
 def test_hybrid_preserves_independent_total_and_verbatim_excerpt(self):
  a,c,r=fixture();a['plan']['mode']='hybrid';a['calculations']=[dict(concept='report',operation='sum',property='amount',value='1234.50',group_by=None,group=None,qualification='original source records',rows=1,unknown_values=0,evidence_ids=['ev'])];a['document_matches']=[dict(evidence_id='ev',text=a['citations']['ev']['observed_content']['text'])]
  v=present_answer(a,c,r);self.assertEqual(v['kind'],'calculation');self.assertEqual(v['metrics'][0]['value'],'1,234.50');self.assertTrue(v['excerpts'])
 def test_connection_path_counts_are_not_unique_entity_counts(self):
  a,c,r=fixture();a['citations']['ev']['locator']['kind']='csv_row';a['connections']=[dict(from_concept='order',to_concept='settlement',from_name='Order',to_name='Settlement',route=[dict(to_concept='journal'),dict(to_concept='settlement')],matched_paths=4,distinct_source_records=3,distinct_target_records=2,examples=[dict(evidence_ids=['ev'])])]
  v=present_answer(a,c,r);self.assertEqual(v['kind'],'connection');self.assertIn('Journal',v['lead']);self.assertEqual(v['connections'][0]['paths'],4);self.assertEqual(v['connections'][0]['source_records'],3);self.assertEqual(v['connections'][0]['target_records'],2)

class PersistedPresentationTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.answers=[]
  with sqlite3.connect((ROOT/'runtime/questions.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
   for qid,raw in db.execute("select question_id,payload from question_artifacts where name='verified_answer'"):
    ctx={n:json.loads(p) for n,p in db.execute("select name,payload from question_artifacts where question_id=? and name in ('catalog','retrieval')",(qid,))}
    cls.answers.append((qid,json.loads(raw),ctx))
 def test_all_existing_verified_answers_present_without_model_calls(self):
  kinds=set()
  with patch('ontoweave.graphrag_graph.QuestionWorkflow.ask',side_effect=AssertionError('API prohibited')):
   for qid,a,ctx in self.answers:
    with self.subTest(question=qid):
     before=copy.deepcopy(a);v=present_answer(a,ctx.get('catalog'),ctx.get('retrieval'));self.assertEqual(a,before);self.assertTrue(v['lead']);kinds.add(v['kind'])
     for source in v['sources']:self.assertIn(source['evidence_id'],a['citations'])
  self.assertTrue({'report','document','connection','calculation','clarification','planning_error'}<=kinds)
 def test_saved_eob_facts_match_actual_validated_projection(self):
  candidates=[entry for entry in self.answers if entry[1]['status']=='Answered' and any(r['values'].get('outcome') and r['locator']['path'].endswith('.pdf') for r in entry[1]['records'])]
  self.assertTrue(candidates)
  for _,a,ctx in candidates:
   v=present_answer(a,ctx.get('catalog'),ctx.get('retrieval'))
   for group in v['record_groups']:
    for row in group['rows']:
     self.assertTrue(row['source_refs']);self.assertTrue(all(n in {s['number'] for s in v['sources']} for n in row['source_refs']))
 def test_streamlit_answer_types_refresh_and_hide_technical_json(self):
  artifact=json.loads(next((ROOT/'runtime/publications').glob('fd782*.json')).read_text(encoding='utf-8'))
  active=dict(version=artifact['ontology']['version'],ontology=artifact['ontology'],stats=dict(nodes=len(artifact['nodes']),instances=sum(n['kind']=='Entity' for n in artifact['nodes']),relationships=len(artifact['edges'])))
  selected={}
  for qid,a,ctx in reversed(self.answers):selected.setdefault(present_answer(a,ctx.get('catalog'),ctx.get('retrieval'))['kind'],qid)
  with patch('ontoweave.ui_service.UIService.active',return_value=active),patch('ontoweave.graphrag_graph.QuestionWorkflow.ask',side_effect=AssertionError('No paid call')):
   for kind,qid in selected.items():
    with self.subTest(kind=kind):
     app=AppTest.from_file(ROOT/'app.py',default_timeout=40);app.session_state['workspace']='Ask Enterprise AI';app.session_state['nav']='Ask Enterprise AI';app.session_state['chosen_question']=qid;app.run();self.assertFalse(app.exception)
     app.run();self.assertFalse(app.exception)
     labels={e.label for e in app.expander};self.assertIn('Execution details',labels);self.assertIn('Technical records, calculations and graph details',labels)
     def walk(node,expanded=False):
      expanded=expanded or getattr(node,'type','')=='expander'
      if getattr(node,'type','')=='json':self.assertTrue(expanded,'Technical JSON must be expandable')
      for child in getattr(node,'children',{}).values():walk(child,expanded)
     walk(app._tree)
