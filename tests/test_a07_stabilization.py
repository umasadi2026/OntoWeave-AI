"""Generic stabilization invariants plus source-independent offline replays."""
import copy,csv,json,sqlite3,sys,tempfile,unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch
from langchain_core.messages import AIMessage
from ontoweave.qa_models import QuestionPlan,QueryRequest,DocumentRequest,Scope,Filter,FilterGroup,validate_plan
from ontoweave.qa_retrieval import retrieve,matches
from ontoweave.qa_answer_validation import page_records,verify_answer_data
from ontoweave.qa_request import validate_request_plan,request_signature
from ontoweave.qa_documents import labeled_spans
from ontoweave.graphrag_graph import QuestionWorkflow,render_answer,strict_plan_tool,planning_catalog,SYSTEM
from a07_snapshot_fixture import SnapshotKnowledge,SnapshotGraph,ROOT,Trace,no_api

PREFIX_QID='qa-3bfb135db609417788891f970ed8f50d'
DOC_QID='qa-9d43c3df0a8e4258a7a28d279e21f0b0'

def saved(qid,name):
 with sqlite3.connect((ROOT/'runtime/questions.sqlite3').as_uri()+'?mode=ro',uri=True) as db:return json.loads(db.execute('select payload from question_artifacts where question_id=? and name=?',(qid,name)).fetchone()[0])

def prefix_request(k):
 raw=saved(PREFIX_QID,'plan_attempt_0')['proposed_plan'];concept=raw['root_concept'];field=raw['filters'][0]['property']
 groups=[FilterGroup(junction='any',filters=[Filter(property=field,operator='starts_with',value=f['value']) for f in raw['filters']])]
 sources=sorted({n['props']['source_id'] for n in k.nodes.values() if n['kind']=='Entity' and n['props']['concept_key']==concept})
 req=QueryRequest(task='records',concepts=[concept],answer_sources=sources,scopes=[Scope(concept=concept,filter_groups=groups)],fields=raw['display_properties'],exhaustive=True)
 plan=QuestionPlan(request=req,mode='structured',root_concept=concept,filter_groups=groups,display_properties=raw['display_properties'],page_size=3)
 return req,plan,raw

def document_request(k):
 raw=saved(DOC_QID,'plan_attempt_0')['proposed_plan'];concept=raw['root_concept'];info=k.catalog['document_evidence'][concept]
 # Literal observed labels/values are the typed interpretation for this replay,
 # not application aliases and not independently derived expected answers.
 doc=DocumentRequest(concept=concept,fields=['Reported reason'],filters=[Filter(property='Outcome',operator='eq',value='Denied')],coverage='complete')
 req=QueryRequest(task='document_content',concepts=[concept],answer_sources=info['source_ids'],document=doc,exhaustive=True)
 plan=QuestionPlan(request=req,mode='document',root_concept=concept,document=doc,page_size=3)
 return req,plan,raw

class ScriptedModel:
 def __init__(self,plans):self.plans=plans;self.calls=0;self.messages=[]
 def bind_tools(self,*a,**kw):return self
 def bind(self,**kw):return self
 def invoke(self,messages,**kw):
  self.messages.append(messages);plan=self.plans[min(self.calls,len(self.plans)-1)];self.calls+=1
  return AIMessage(content='',tool_calls=[dict(name='QuestionPlan',args=plan.model_dump(),id='offline-script')],usage_metadata=dict(input_tokens=100,output_tokens=100,total_tokens=200))

class StabilizationTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.k=SnapshotKnowledge(ROOT,SnapshotGraph())
 def test_singleton_records_normalize_without_inventing_relationship(self):
  _,p,_=prefix_request(self.k);p.connection_concepts=[p.root_concept];out=validate_plan(p,self.k.catalog)
  self.assertEqual(out.intent,'records');self.assertEqual(out.connection_concepts,[]);self.assertFalse(out.traversals)
 def test_real_single_endpoint_connection_still_rejected(self):
  _,p,_=prefix_request(self.k);p.request=None;p.intent='connections';p.connection_concepts=[p.root_concept]
  with self.assertRaises(ValueError):validate_plan(p,self.k.catalog)
 def test_prefix_literal_case_and_missing_values(self):
  catalog=dict(concepts={'item':dict(properties={'name':dict(type='text')})})
  def node(v):return dict(props=dict(concept_key='item',values_json=json.dumps(dict(name=v))))
  self.assertTrue(matches(node('Straße'),[Filter(property='name',operator='starts_with',value='STRASSE')],catalog))
  self.assertFalse(matches(node('Straße'),[Filter(property='name',operator='starts_with',value='STRASSE',case_sensitive=True)],catalog))
  self.assertFalse(matches(node('Alpha'),[Filter(property='name',operator='starts_with',value='A%')],catalog))
  self.assertFalse(matches(node(None),[Filter(property='name',operator='ne',value='A')],catalog))
  self.assertTrue(matches(node(None),[Filter(property='name',operator='is_missing')],catalog))
  self.assertFalse(matches(node('alpha'),[Filter(property='name',operator='eq',value='ALPHA')],catalog))
  self.assertTrue(matches(node('alpha'),[Filter(property='name',operator='eq',value='ALPHA',case_sensitive=False)],catalog))
 def test_explicit_and_or_group_semantics(self):
  catalog=dict(concepts={'item':dict(properties={'name':dict(type='text'),'state':dict(type='text')})})
  node=dict(props=dict(concept_key='item',values_json=json.dumps(dict(name='Summer',state='active'))))
  group=FilterGroup(junction='any',filters=[Filter(property='name',operator='starts_with',value='A'),Filter(property='name',operator='starts_with',value='S')])
  self.assertTrue(matches(node,[Filter(property='state',operator='eq',value='active')],catalog,[group]))
  group.junction='all';self.assertFalse(matches(node,[],catalog,[group]))
 def test_filter_bounds_and_unsupported_fields_rejected(self):
  _,p,_=prefix_request(self.k);p.request=None;p.filter_groups=[FilterGroup(junction='all',filters=[Filter(property='given_name',operator='contains',value='a')]*6)]*4;p.filters=[Filter(property='given_name',operator='eq',value='x')]
  with self.assertRaises(ValueError):validate_plan(p,self.k.catalog)
  with self.assertRaises(ValueError):Filter(property='given_name',operator='regex',value='.*')
  with self.assertRaises(ValueError):FilterGroup(junction='any',filters=[])
 def test_repair_cannot_change_contains_to_prefix_in_locked_request(self):
  request,p,raw=prefix_request(self.k);bad=QuestionPlan.model_validate(dict(raw,request=request.model_dump()))
  with self.assertRaisesRegex(ValueError,'predicate'):validate_plan(bad,self.k.catalog)
  self.assertEqual(request_signature(request),request_signature(copy.deepcopy(request)))
 def test_document_plan_cannot_substitute_remittance_source(self):
  request,_,_=document_request(self.k);bad=saved(DOC_QID,'plan_attempt_1')['proposed_plan'];bad['request']=request.model_dump()
  with self.assertRaises(ValueError):validate_plan(QuestionPlan.model_validate(bad),self.k.catalog)
 def test_document_predicates_cannot_be_another_concept_property(self):
  _,p,_=document_request(self.k);p.request=None;p.document.filters=[Filter(property='reason_text',operator='eq',value='x')]
  with self.assertRaises(ValueError):validate_plan(p,self.k.catalog)
 def test_exhaustive_request_cannot_use_ranked_subset(self):
  req,p,_=document_request(self.k);req.document.coverage='relevant';p.document.coverage='relevant';p.vector_query='source statements'
  with self.assertRaisesRegex(ValueError,'complete'):validate_plan(p,self.k.catalog)
 def test_original_document_scan_covers_pages_and_never_calls_vector(self):
  _,p,_=document_request(self.k);p.vector_query='optional hint which must not trigger an embedding';p=validate_plan(p,self.k.catalog)
  result=retrieve(self.k,p,no_api,Trace());coverage=result['document_coverage'];self.assertTrue(coverage['complete']);self.assertEqual(coverage['pages_scanned'],self.k.catalog['document_evidence'][p.root_concept]['page_count'])
  self.assertTrue(result['document_statements']);self.assertEqual(result['documents'],[])
 def test_missing_authorized_page_blocks_exhaustive_claim(self):
  k=copy.copy(self.k);k.nodes=copy.deepcopy(k.nodes)
  _,p,_=document_request(k)
  page=next(n for n in k.nodes.values() if n['kind']=='Evidence' and json.loads(n['props']['locator_json']).get('kind')=='pdf_page')
  content=json.loads(page['props']['content_json']);content['page_count']=2;page['props']['content_json']=json.dumps(content)
  with self.assertRaisesRegex(ValueError,'coverage'):retrieve(k,validate_plan(p,k.catalog),no_api,Trace())
 def test_repeated_document_fields_keep_all_original_values(self):
  spans=labeled_spans('Decision: Accept\nDecision: Review\nReason: Source A\n')
  self.assertEqual([s['value'] for s in spans['Decision']],['Accept','Review'])
  for obs in spans['Decision']:self.assertEqual('Decision: '+obs['value'],obs['quote'])
 def test_source_differences_are_context_only_and_not_primary_reasons(self):
  _,p,_=document_request(self.k);p=validate_plan(p,self.k.catalog);r=retrieve(self.k,p,no_api,Trace())
  self.assertTrue(r['source_differences'])
  for difference in r['source_differences']:
   self.assertEqual(difference['answer_role'],'context_only');self.assertIn('not approved semantic equivalence',difference['status'])
   self.assertTrue(difference['context_evidence_ids']);self.assertNotEqual(difference['document_value'],difference['context_value'])
 def test_no_context_when_locked_request_forbids_it(self):
  _,p,_=document_request(self.k);p.request.allow_related_context=False;r=retrieve(self.k,validate_plan(p,self.k.catalog),no_api,Trace());self.assertEqual(r['source_differences'],[])
 def test_pagination_retains_every_record_and_rejects_invalid_page(self):
  _,p,_=prefix_request(self.k);p=validate_plan(p,self.k.catalog);r=retrieve(self.k,p,no_api,Trace());a=render_answer('Offline source replay',p,r,self.k)
  pages=[page_records(a['records'],p.root_concept,i,p.page_size) for i in range(1,a['pagination'][p.root_concept]['total_pages']+1)]
  ids=[item['entity_id'] for page in pages for item in page['items']]
  self.assertEqual(len(ids),len(set(ids)));self.assertEqual(set(ids),{n['id'] for n in r['selections'][p.root_concept]});self.assertGreater(len(ids),5)
  with self.assertRaises(ValueError):page_records(a['records'],p.root_concept,0)
 def test_verifier_detects_omission_and_quote_tampering(self):
  _,p,_=document_request(self.k);p=validate_plan(p,self.k.catalog);r=retrieve(self.k,p,no_api,Trace());a=render_answer('Offline source replay',p,r,self.k);verify_answer_data(self.k,p,r,a)
  a['document_statements'][0]['values'][p.document.fields[0]]='fabricated'
  with self.assertRaises(ValueError):verify_answer_data(self.k,p,r,a)
 def test_request_repair_is_locked_and_bounded_in_persistent_workflow(self):
  request,good,raw=prefix_request(self.k);bad=QuestionPlan.model_validate(dict(raw,request=request.model_dump()));model=ScriptedModel([bad,good])
  with tempfile.TemporaryDirectory() as temp:
   graph=SnapshotGraph();flow=QuestionWorkflow(Path(temp),model=model,graph=graph,knowledge_factory=SnapshotKnowledge)
   a=flow.ask('Offline replay of original name-prefix question');self.assertEqual(a['status'],'Answered');self.assertEqual(model.calls,2);self.assertTrue(a['answer_validation']['request_fidelity_validated'])
   other=ScriptedModel([good]);again=QuestionWorkflow(Path(temp),model=other,graph=graph,knowledge_factory=SnapshotKnowledge).resume(a['question_id']);self.assertEqual(a,again);self.assertEqual(other.calls,0)
 def test_repair_scope_drift_rejected_without_retrieval(self):
  req,good,raw=document_request(self.k);bad=QuestionPlan.model_validate(dict(raw,request=req.model_dump()))
  drift=good.model_copy(deep=True);drift.request.answer_sources=[];model=ScriptedModel([bad,drift])
  with tempfile.TemporaryDirectory() as temp:
   graph=SnapshotGraph();flow=QuestionWorkflow(Path(temp),model=model,graph=graph,knowledge_factory=SnapshotKnowledge);a=flow.ask('Offline source-scope fidelity test')
   self.assertEqual(a['status'],'Planning failed');self.assertEqual(model.calls,2);self.assertFalse(graph.calls)
 def test_production_schema_requires_request_and_observed_document_labels(self):
  schema=strict_plan_tool(self.k.catalog)['function']['parameters'];self.assertEqual(schema['properties']['request'],{'$ref':'#/$defs/QueryRequest'})
  labels=schema['$defs']['DocumentLabelKey']['enum'];self.assertEqual(set(labels),{s for info in self.k.catalog['document_evidence'].values() for s in info['labels']})

 def test_prefix_replay_equals_independent_original_database_query(self):
  from a07_source_oracles import independent_prefix_names
  _,p,_=prefix_request(self.k);p=validate_plan(p,self.k.catalog);r=retrieve(self.k,p,no_api,Trace());a=render_answer('Offline literal-prefix replay',p,r,self.k)
  expected,_=independent_prefix_names(self.k,p);fields=p.display_properties[0].properties
  actual=Counter(tuple(record['values'][field] for field in fields) for record in a['records'] if record['concept']==p.root_concept)
  self.assertEqual(actual,expected)
 def test_document_replay_equals_original_pdfs_and_separate_original_csv(self):
  from a07_source_oracles import independent_document_reasons,independent_related_differences
  _,p,_=document_request(self.k);p=validate_plan(p,self.k.catalog);r=retrieve(self.k,p,no_api,Trace())
  expected,pages=independent_document_reasons(self.k,p)
  self.assertEqual({(s['locator']['path'],s['locator']['page']):s['values'][p.document.fields[0]] for s in r['document_statements']},expected)
  self.assertEqual(r['document_coverage']['pages_scanned'],len(pages))
  wanted=independent_related_differences(self.k,p,expected,saved(DOC_QID,'plan_attempt_1')['proposed_plan'])
  got=Counter()
  for difference in r['source_differences']:
   locator=r['citations'][difference['document_evidence_id']]['locator'];got[(locator['path'],locator['page'],difference['document_value'],difference['context_value'])]+=1
  self.assertEqual(got,wanted)

 def test_ranked_vector_subset_is_never_complete_coverage(self):
  k=copy.copy(self.k);k.graph=SnapshotGraph();req,p,_=document_request(k);req.exhaustive=False;req.document.coverage='relevant';p.document.coverage='relevant';p.vector_query='source wording'
  chunk=next(n for n in k.nodes.values() if n['kind']=='Chunk');hit=dict(id=chunk['id'],score=0.8,**chunk['props'])
  k.graph.vector=lambda *args:[hit]
  p=validate_plan(p,k.catalog);r=retrieve(k,p,lambda _:[],Trace());a=render_answer('Ranked evidence sample',p,r,k)
  self.assertFalse(r['document_coverage']['complete']);self.assertLess(r['document_coverage']['pages_scanned'],r['document_coverage']['pages_expected']);self.assertEqual(a['status'],'Partial answer')
 def test_empty_document_scope_does_not_fall_back_or_embed(self):
  req,p,_=document_request(self.k);req.exhaustive=False;req.document.coverage='relevant';p.document.coverage='relevant';p.vector_query='source wording'
  prop=next(key for key,info in self.k.catalog['concepts'][p.root_concept]['properties'].items() if 'identifier' in key and info['unknown']==0)
  f=Filter(property=prop,operator='eq',value='no-such-source-value');p.filters=[f];req.scopes=[Scope(concept=p.root_concept,filters=[f])]
  r=retrieve(self.k,validate_plan(p,self.k.catalog),no_api,Trace());self.assertEqual(r['documents'],[]);self.assertEqual(r['document_statements'],[])
 def test_missing_document_field_is_partial_not_a_substituted_reason(self):
  k=copy.copy(self.k);k.nodes=copy.deepcopy(k.nodes);_,p,_=document_request(k)
  page=next(n for n in k.nodes.values() if n['kind']=='Evidence' and 'Outcome: Denied' in json.loads(n['props'].get('content_json','{}')).get('text',''))
  content=json.loads(page['props']['content_json']);content['text']='Outcome: Denied\nReported reason:    \n';page['props']['content_json']=json.dumps(content)
  p=validate_plan(p,k.catalog);r=retrieve(k,p,no_api,Trace());a=render_answer('Incomplete source field',p,r,k)
  self.assertFalse(r['document_coverage']['complete']);self.assertTrue(r['document_coverage']['missing_fields']);self.assertEqual(a['status'],'Partial answer')
  self.assertTrue(any(s['values'][p.document.fields[0]] is None for s in a['document_statements']))
 def test_mixed_page_outcomes_do_not_create_invented_field_pairings(self):
  k=copy.copy(self.k);k.nodes=copy.deepcopy(k.nodes);_,p,_=document_request(k)
  page=next(n for n in k.nodes.values() if n['kind']=='Evidence' and 'Outcome: Denied' in json.loads(n['props'].get('content_json','{}')).get('text',''))
  content=json.loads(page['props']['content_json']);content['text']='Outcome: Denied\nOutcome: Paid\nReported reason: First statement\nReported reason: Second statement\n';page['props']['content_json']=json.dumps(content)
  r=retrieve(k,validate_plan(p,k.catalog),no_api,Trace());self.assertTrue(r['document_coverage']['ambiguous_bindings']);self.assertFalse(r['document_coverage']['complete'])
 def test_full_original_page_channel_is_not_an_ontology_attribute(self):
  req,p,_=document_request(self.k);req.document.fields=['@text'];req.document.filters=[];p.document=req.document
  r=retrieve(self.k,validate_plan(p,self.k.catalog),no_api,Trace());self.assertTrue(r['document_coverage']['complete'])
  for item in r['document_statements']:self.assertEqual(item['values']['@text'],r['citations'][item['evidence_id']]['observed_content']['text'])
  self.assertNotIn('@text',self.k.catalog['concepts'][p.root_concept]['properties'])
 def test_cohort_omission_detected_even_when_answer_and_pagination_agree(self):
  _,p,_=prefix_request(self.k);p=validate_plan(p,self.k.catalog);r=retrieve(self.k,p,no_api,Trace());r['selections'][p.root_concept].pop();a=render_answer('Omission test',p,r,self.k)
  with self.assertRaisesRegex(ValueError,'lost requested records'):verify_answer_data(self.k,p,r,a)
 def test_read_only_cli_and_existing_ui_paginate_without_new_model_call(self):
  import io
  from contextlib import redirect_stdout
  from streamlit.testing.v1 import AppTest
  from ontoweave.ui_service import UIService
  from ontoweave.stage5 import main
  from ontoweave.answer_presentation import label
  _,p,_=prefix_request(self.k);model=ScriptedModel([p])
  with tempfile.TemporaryDirectory() as temp:
   root=Path(temp);graph=SnapshotGraph();flow=QuestionWorkflow(root,model=model,graph=graph,knowledge_factory=SnapshotKnowledge);answer=flow.ask('Offline pagination record query')
   capture=io.StringIO()
   with patch('sys.argv',['stage5','--root',str(root),'page',answer['question_id'],'--concept',p.root_concept,'--page','2','--page-size','3']),redirect_stdout(capture):self.assertEqual(main(),0)
   output=json.loads(capture.getvalue());self.assertEqual(len(output['items']),3);self.assertEqual(output['total_records'],len(answer['records']))
   svc=UIService(root)
   with patch('ontoweave.ui_pages.service',return_value=svc),patch.object(svc,'active',return_value={'version':graph.version}):
    app=AppTest.from_file(ROOT/'app.py',default_timeout=40);app.session_state['workspace']='Ask Enterprise AI';app.session_state['nav']='Ask Enterprise AI';app.run();self.assertFalse(app.exception)
    picker=next(widget for widget in app.selectbox if widget.label.startswith('Page'))
    picker.set_value(2).run();self.assertFalse(app.exception);self.assertEqual(model.calls,1)
    table=next(frame.value for frame in app.dataframe if label(p.display_properties[0].properties[0]) in frame.value.columns);self.assertEqual(len(table),3)
