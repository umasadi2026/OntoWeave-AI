"""Offline bounded repair and ontology-constrained planning tests."""
import unittest,tempfile,json
from pathlib import Path
from langchain_core.messages import AIMessage
from ontoweave.graphrag_graph import QuestionWorkflow,strict_plan_tool,planning_catalog
from ontoweave.qa_models import QuestionPlan,validate_plan,Traversal,Display
import test_stage5 as fixtures
import test_qa_connection_scopes as connections

class SequenceModel(fixtures.FakeModel):
 def __init__(self,plans):super().__init__();self.plans=plans;self.messages=[]
 def invoke(self,messages,**kwargs):
  self.messages.append(messages);value=self.plans[min(self.calls,len(self.plans)-1)];self.calls+=1
  return AIMessage(content='',tool_calls=[] if value is None else [dict(name='QuestionPlan',args=value.model_dump(),id='synthetic')],usage_metadata=dict(input_tokens=100,output_tokens=50,total_tokens=150))

class PlanRepairTests(unittest.TestCase):
 def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.graph=fixtures.FakeGraph()
 def tearDown(self):self.tmp.cleanup()
 def workflow(self,model,**kwargs):return QuestionWorkflow(self.root,model=model,graph=self.graph,knowledge_factory=fixtures.FakeKnowledge,**kwargs)
 def test_single_repair_uses_specific_error_and_schema(self):
  model=SequenceModel([QuestionPlan(mode='structured',root_concept='invented'),fixtures.plan()]);flow=self.workflow(model);a=flow.ask('Synthetic record totals')
  self.assertEqual(a['status'],'Answered');self.assertEqual(model.calls,2)
  message=json.loads(model.messages[1][-1].content);self.assertEqual(message['validation_error'],'Unknown root concept')
  self.assertIn('approved_active_catalog',json.loads(model.messages[1][1].content));self.assertEqual(flow.store.get('rejected_interpretation')['validation_reason'],'Unknown root concept')
 def test_second_invalid_is_internal_failure_and_no_retrieval(self):
  model=SequenceModel([QuestionPlan(mode='structured',root_concept='invented')]);flow=self.workflow(model);a=flow.ask('Synthetic records')
  self.assertEqual(a['status'],'Planning failed');self.assertEqual(model.calls,2);self.assertFalse(self.graph.calls);self.assertEqual(a['planning_failure']['repair_attempts'],1)
 def test_genuine_ambiguity_has_no_repair(self):
  model=SequenceModel([QuestionPlan(mode='unanswerable',clarification='Which approved period or population is intended?')]);a=self.workflow(model).ask('Synthetic ambiguous scope')
  self.assertEqual(a['status'],'Needs clarification');self.assertEqual(model.calls,1);self.assertFalse(self.graph.calls)
 def test_missing_tool_call_repaired_once(self):
  model=SequenceModel([None,fixtures.plan()]);self.assertEqual(self.workflow(model).ask('Synthetic totals')['status'],'Answered');self.assertEqual(model.calls,2)
 def test_disconnected_connection_intent_requests_repair(self):
  p=QuestionPlan(mode='structured',intent='connections',connection_concepts=['header','payment'],root_concept='header',additional_scopes=[dict(concept='payment')]);good=fixtures.plan();good.intent='connections';good.connection_concepts=['header','payment']
  model=SequenceModel([p,good]);a=self.workflow(model).ask('Synthetic connections');self.assertEqual(a['status'],'Answered');self.assertEqual(model.calls,2)
  self.assertIn('disconnected',json.loads(model.messages[1][-1].content)['validation_error'])
 def test_exact_duplicate_traversal_normalized_without_repair(self):
  p=fixtures.plan();p.traversals.append(p.traversals[0]);model=SequenceModel([p]);flow=self.workflow(model);a=flow.ask('Synthetic connected records')
  self.assertEqual(a['status'],'Answered');self.assertEqual(model.calls,1);self.assertEqual(len(flow.store.get('plan')['traversals']),1);self.assertIn('original_plan',flow.store.get('plan_normalization'))
 def test_compatible_display_references_merge(self):
  p=fixtures.plan();p.display_properties=[Display(concept='header',properties=['code']),Display(concept='header',properties=['amount','code'])]
  out=validate_plan(p,fixtures.FakeKnowledge(self.root,self.graph).catalog);self.assertEqual(out.display_properties[0].properties,['code','amount'])
 def test_true_cycle_still_rejected(self):
  fixture=connections.ConnectionTests();fixture.setUp();p=fixture.plan();fixture.catalog['relations']['ac']=dict(from_concept='a',to_concept='c',semantic_id='ac');p.traversals.append(Traversal(relation='ac',from_concept='a',to_concept='c'))
  with self.assertRaises(ValueError):validate_plan(p,fixture.catalog)
 def test_schema_binds_relation_and_direction(self):
  c=fixtures.FakeKnowledge(self.root,self.graph).catalog;variants=strict_plan_tool(c)['function']['parameters']['$defs']['Traversal']['anyOf']
  actual={(v['properties']['relation']['enum'][0],v['properties']['from_concept']['enum'][0],v['properties']['to_concept']['enum'][0]) for v in variants}
  self.assertEqual(actual,{('r','header','payment'),('r','payment','header')})
 def test_routes_derived_only_from_approved_topology(self):
  fixture=connections.ConnectionTests();fixture.setUp();c=planning_catalog(fixture.catalog)
  for start,end,steps in c['ontology_connection_routes']:
   current=start
   for key in steps:
    role=fixture.catalog['relations'][key];self.assertIn(current,(role['from_concept'],role['to_concept']));current=role['to_concept'] if current==role['from_concept'] else role['from_concept']
   self.assertEqual(current,end)
 def test_completed_restart_does_not_repeat_repair(self):
  model=SequenceModel([QuestionPlan(mode='structured',root_concept='invented'),fixtures.plan()]);flow=self.workflow(model);a=flow.ask('Synthetic totals');other=SequenceModel([fixtures.plan()]);b=self.workflow(other).resume(a['question_id']);self.assertEqual(a,b);self.assertEqual(other.calls,0)
 def test_budget_blocks_initial_and_repair(self):
  model=SequenceModel([fixtures.plan()])
  with self.assertRaises(Exception):self.workflow(model,budget_target='0.000001').ask('Synthetic totals')
  self.assertEqual(model.calls,0)

 def test_equivalent_filter_order_deduplicates_traversal(self):
  p=fixtures.plan();p.traversals[0].filters=[__import__('ontoweave.qa_models',fromlist=['Filter']).Filter(property='code',operator='eq',value='X'),__import__('ontoweave.qa_models',fromlist=['Filter']).Filter(property='amount',operator='gte',value='1')]
  p=QuestionPlan.model_validate(p.model_dump());other=p.traversals[0].model_copy(deep=True);other.filters.reverse();p.traversals.append(other)
  self.assertEqual(len(validate_plan(p,fixtures.FakeKnowledge(self.root,self.graph).catalog).traversals),1)
 def test_connection_explanation_uses_requested_anchor(self):
  p=fixtures.plan();p.intent='connections';p.connection_concepts=['payment','header'];model=SequenceModel([p]);a=self.workflow(model).ask('Synthetic inverse connection')
  self.assertEqual(a['connections'][0]['from_concept'],'payment');self.assertEqual(a['connections'][0]['to_concept'],'header')
 def test_connection_endpoint_distance_is_bounded(self):
  edges=[('d','c'),('c','b'),('b','a'),('d','e'),('e','f'),('f','g')]
  c=dict(concepts={key:dict(properties={}) for key in 'abcdefg'},relations={str(i):dict(from_concept=a,to_concept=b) for i,(a,b) in enumerate(edges)})
  p=QuestionPlan(mode='structured',intent='connections',connection_concepts=['a','g'],root_concept='d',traversals=[dict(relation=str(i),from_concept=a,to_concept=b) for i,(a,b) in enumerate(edges)])
  with self.assertRaises(ValueError):validate_plan(p,c)

 def test_out_of_order_path_is_topologically_sorted(self):
  fixture=connections.ConnectionTests();fixture.setUp();p=fixture.plan();p.additional_scopes=[];p.traversals=[Traversal(relation='bc',from_concept='b',to_concept='c'),Traversal(relation='ba',from_concept='a',to_concept='b')]
  out=validate_plan(p,fixture.catalog);self.assertEqual([s.from_concept for s in out.traversals],['a','b']);self.assertEqual([s.relation for s in out.traversals],['ba','bc'])
 def test_unfiltered_reverse_forest_is_oriented_from_root(self):
  fixture=connections.ConnectionTests();fixture.setUp();p=fixture.plan();p.additional_scopes=[];p.traversals=[Traversal(relation='bc',from_concept='c',to_concept='b'),Traversal(relation='ba',from_concept='b',to_concept='a')]
  out=validate_plan(p,fixture.catalog);self.assertEqual([(s.from_concept,s.to_concept) for s in out.traversals],[('a','b'),('b','c')])
 def test_target_predicate_is_not_reversed(self):
  p=QuestionPlan(mode='structured',root_concept='payment',traversals=[dict(relation='r',from_concept='header',to_concept='payment',filters=[dict(property='code',operator='eq',value='X')])])
  with self.assertRaises(ValueError):validate_plan(p,fixtures.FakeKnowledge(self.root,self.graph).catalog)
 def test_source_retention_is_not_reversed(self):
  p=QuestionPlan(mode='structured',root_concept='payment',traversals=[dict(relation='r',from_concept='header',to_concept='payment',retain_sources='matched')])
  with self.assertRaises(ValueError):validate_plan(p,fixtures.FakeKnowledge(self.root,self.graph).catalog)

 def test_explicit_endpoints_promote_stricter_connection_intent(self):
  p=fixtures.plan();p.connection_concepts=['header','payment'];out=validate_plan(p,fixtures.FakeKnowledge(self.root,self.graph).catalog)
  self.assertEqual(out.intent,'connections');self.assertEqual(out.connection_concepts,p.connection_concepts)
  p.traversals=[]
  with self.assertRaises(ValueError):validate_plan(p,fixtures.FakeKnowledge(self.root,self.graph).catalog)
 def test_traversal_filter_schema_is_target_specific(self):
  c=fixtures.FakeKnowledge(self.root,self.graph).catalog;c['concepts']['header']['properties']['header_only']=dict(type='text')
  defs=strict_plan_tool(c)['function']['parameters']['$defs']
  variant=next(v for v in defs['Traversal']['anyOf'] if v['properties']['to_concept']['enum']==['payment'])
  name=variant['properties']['filters']['items']['$ref'].split('/')[-1]
  self.assertNotIn('header_only',defs[name]['properties']['property']['enum'])
 def test_unknown_property_error_identifies_endpoint(self):
  p=fixtures.plan();p.traversals[0].filters=[__import__('ontoweave.qa_models',fromlist=['Filter']).Filter(property='invented',operator='eq',value='x')]
  with self.assertRaisesRegex(ValueError,'payment.invented'):validate_plan(p,fixtures.FakeKnowledge(self.root,self.graph).catalog)
 def test_smaller_output_cap_cannot_raise_original_limit(self):
  model=SequenceModel([fixtures.plan()]);a=self.workflow(model,max_plan_tokens=512).ask('Synthetic bounded records');self.assertEqual(a['status'],'Answered')
  with self.assertRaises(ValueError):self.workflow(model,max_plan_tokens=2201)
