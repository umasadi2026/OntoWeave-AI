"""Offline A07/WF02 adversarial tests: synthetic fixtures, no graph writes or network."""
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from langchain_core.messages import AIMessage
from langchain_core.messages import HumanMessage
from ontoweave.graphrag_graph import QuestionWorkflow, QuestionStore, strict_plan_tool
from ontoweave.qa_models import QuestionPlan, Measure, Filter, validate_plan
from ontoweave.qa_retrieval import calculate, ReadGraph, matches
from ontoweave.qa_budget import QuestionBudget
from ontoweave.llm_budget import BudgetStop
from ontoweave.repository import connect

VERSION='publication:'+'a'*64


def entity(key,concept,amount):
    return dict(id=key,props=dict(concept_key=concept,source_record_id='source:'+key,values_json=json.dumps(dict(amount=amount,code='X')),locator_json=json.dumps(dict(kind='csv_row',path='data/sources/synthetic.csv',physical_row=2))))


class FakeGraph:
    def __init__(self):self.version=VERSION;self.calls=[];self.missing_evidence=False
    def active(self):return dict(version=self.version)
    def run(self,op,**params):
        self.calls.append(op)
        if op=='entities':return [entity('p1','payment','50.00')] if params['concept']=='payment' else [entity('h1','header','100.00'),entity('h2','header','200.00')]
        if op=='links':return [dict(id='r1',start='h1',end='p1',props=dict(semantic_id='approved:r')),dict(id='r2',start='h2',end='p1',props=dict(semantic_id='approved:r'))]
        if op=='entity_ids':return [entity('p1','payment','50.00')]
        if op=='evidence':return [] if self.missing_evidence else [dict(entity=i,evidence='e1') for i in params['ids']]
        raise AssertionError('Unapproved query operation')
    def close(self):pass


class FakeKnowledge:
    def __init__(self,root,graph):
        self.graph=graph;self.version=VERSION
        self.catalog=dict(concepts={k:dict(name=k,properties=dict(amount=dict(type='decimal'),code=dict(type='text'))) for k in ('header','payment')},relations=dict(r=dict(from_concept='header',to_concept='payment',semantic_id='approved:r')),limitations=['Synthetic limitations'])
        self.ontology=dict(limitations=['Synthetic missing observations do not establish receipt.'],exceptions=[dict(status='quarantined',content='Synthetic conflict')],financial_policy=dict(aggregation='original source record'))
        self.nodes=dict(e1=dict(kind='Evidence',props=dict(content_json=json.dumps(dict(amount='100.00')),locator_json=json.dumps(dict(kind='csv_row',path='data/sources/synthetic.csv',physical_row=2)),fingerprint='synthetic',source_id='S02')))
    def validate_authority(self):pass


def plan():
    return QuestionPlan(mode='structured',root_concept='header',traversals=[dict(relation='r',from_concept='header',to_concept='payment')],measures=[dict(concept='header',operation='sum',property='amount'),dict(concept='payment',operation='sum',property='amount')])


class FakeModel:
    def __init__(self,p=None):self.plan=p or plan();self.calls=0
    def bind_tools(self,*a,**k):return self
    def bind(self,**k):return self
    def invoke(self,*a,**k):
        self.calls+=1
        return AIMessage(content='',tool_calls=[dict(name='QuestionPlan',args=self.plan.model_dump(),id='synthetic_call')],usage_metadata=dict(input_tokens=100,output_tokens=50,total_tokens=150))


class Stage5Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.graph=FakeGraph();self.model=FakeModel()
    def tearDown(self):self.tmp.cleanup()
    def workflow(self,**kwargs):
        return QuestionWorkflow(self.root,model=kwargs.pop('model',self.model),graph=self.graph,knowledge_factory=FakeKnowledge,**kwargs)
    def test_financial_grain_duplicate_paths_not_amounts(self):
        rows=[entity('a','header','100.00'),entity('a','header','100.00'),entity('b','header','100.00')]
        result=calculate(rows,Measure(concept='header',operation='sum',property='amount'))[0]
        self.assertEqual(result['value'],'200.00');self.assertEqual(result['rows'],2)
    def test_unknown_amounts_never_zero(self):
        m=Measure(concept='header',operation='sum',property='amount')
        self.assertIsNone(calculate([entity('a','header',None)],m)[0]['value'])
        out=calculate([entity('a','header',None),entity('b','header','1.25')],m)[0]
        self.assertEqual(out['value'],'1.25');self.assertEqual(out['unknown_values'],1);self.assertIn('incomplete',out['qualification'])
    def test_conflicting_grain_rejected(self):
        a=entity('a','header','1');b=entity('b','header','2');b['props']['source_record_id']=a['props']['source_record_id']
        with self.assertRaises(ValueError):calculate([a,b],Measure(concept='header',operation='sum',property='amount'))
    def test_nonfinite_amount_rejected(self):
        with self.assertRaises(ValueError):calculate([entity('a','header','NaN')],Measure(concept='header',operation='sum',property='amount'))
    def test_date_predicates_preserve_original_and_reject_ambiguous_dates(self):
        n=entity('a','header','1');n['props']['values_json']=json.dumps(dict(code='20261103'))
        catalog=FakeKnowledge(self.root,self.graph).catalog
        self.assertTrue(matches(n,[Filter(property='code',operator='date_gte',value='2026-11-01')],catalog))
        self.assertEqual(json.loads(n['props']['values_json'])['code'],'20261103')
        with self.assertRaises(ValueError):matches(n,[Filter(property='code',operator='date_gte',value='11/01/2026')],catalog)
    def test_grouped_exact_decimal(self):
        out=calculate([entity('a','header','0.1'),entity('b','header','0.2')],Measure(concept='header',operation='sum',property='amount',group_by='code'))[0]
        self.assertEqual(out['value'],'0.3');self.assertEqual(out['group'],'X')
    def test_disallowed_query_and_code_fields_rejected(self):
        with self.assertRaises(ValueError):QuestionPlan.model_validate(dict(mode='structured',root_concept='header',cypher='MATCH (n) DELETE n'))
        read=ReadGraph.__new__(ReadGraph)
        with self.assertRaises(KeyError):read.run('DELETE')
    def test_strict_server_schema_has_no_free_form_projection_dictionary(self):
        tool=strict_plan_tool(FakeKnowledge(self.root,self.graph).catalog);self.assertTrue(tool['function']['strict'])
        self.assertEqual(tool['function']['parameters']['$defs']['PropertyKey']['enum'],['amount','code'])
        def check(value):
            if isinstance(value,dict):
                if value.get('type')=='object':
                    self.assertFalse(value['additionalProperties']);self.assertEqual(set(value['required']),set(value['properties']))
                for item in value.values():check(item)
            elif isinstance(value,list):
                for item in value:check(item)
        check(tool['function']['parameters'])
        with self.assertRaises(ValueError):QuestionPlan.model_validate(dict(mode='structured',root_concept='header',display_properties={'amount':1}))
    def test_server_projection_properties_are_bound_to_each_concept(self):
        catalog=FakeKnowledge(self.root,self.graph).catalog
        catalog['concepts']['payment']['properties']['payment_only']=dict(type='text')
        schema=strict_plan_tool(catalog)['function']['parameters']
        variants=schema['$defs']['Display']['anyOf']
        header=next(v for v in variants if v['properties']['concept']['enum']==['header'])
        self.assertNotIn('payment_only',header['properties']['properties']['items']['enum'])
    def test_unknown_semantics_and_text_arithmetic_rejected(self):
        catalog=FakeKnowledge(self.root,self.graph).catalog
        for p in [QuestionPlan(mode='structured',root_concept='invented'),QuestionPlan(mode='structured',root_concept='header',measures=[dict(concept='header',operation='sum',property='code')])]:
            with self.assertRaises(ValueError):validate_plan(p,catalog)
    def test_unapproved_relationship_and_endpoint_rejected(self):
        p=plan();p.traversals[0].relation='invented'
        with self.assertRaises(ValueError):validate_plan(p,FakeKnowledge(self.root,self.graph).catalog)
    def test_full_workflow_citations_and_deduplicated_measure(self):
        out=self.workflow().ask('Synthetic separate header and payment totals')
        self.assertEqual([m['value'] for m in out['calculations']],['300.00','50.00'])
        self.assertEqual(out['verification']['citations_verified'],1);self.assertEqual(out['verification']['calculations_recomputed'],2)
        self.assertEqual(self.model.calls,1);self.assertEqual(out['usage']['chat_requests'],1)
        self.assertIn('quarantined',json.dumps(out['exceptions']))
        self.assertFalse(out['optional_finding_proposed'])
    def test_independent_scope_aggregates_require_no_invented_join(self):
        p=plan();p.traversals=[];p.additional_scopes=[__import__('ontoweave.qa_models',fromlist=['Scope']).Scope(concept='payment')]
        out=self.workflow(model=FakeModel(p)).ask('Synthetic two independent totals')
        self.assertEqual([m['value'] for m in out['calculations']],['300.00','50.00'])
        self.assertEqual(out['graph_paths'],[])
    def test_restart_completed_question_no_llm(self):
        out=self.workflow().ask('Synthetic counts')
        other=FakeModel();again=self.workflow(model=other).resume(out['question_id'])
        self.assertEqual(again,out);self.assertEqual(other.calls,0)
    def test_failed_answer_resumes_from_checkpoint_without_reinterpreting(self):
        flow=self.workflow()
        with patch.object(flow,'answer',side_effect=RuntimeError('Synthetic interruption')):
            with self.assertRaises(RuntimeError):flow.ask('Synthetic interrupted question')
        qid=flow.store.run_id;out=self.workflow().resume(qid)
        self.assertEqual(out['status'],'Answered');self.assertEqual(self.model.calls,1)
    def test_missing_evidence_fails_closed(self):
        self.graph.missing_evidence=True
        with self.assertRaises(ValueError):self.workflow().ask('Synthetic question')
    def test_unanswerable_no_retrieval_or_invented_answer(self):
        model=FakeModel(QuestionPlan(mode='unanswerable',clarification='Synthetic future forecast absent from approved semantics.'))
        out=self.workflow(model=model).ask('Synthetic future forecast')
        self.assertEqual(out['status'],'Needs clarification');self.assertEqual(self.graph.calls,[]);self.assertEqual(out['citations'],{})
    def test_invalid_interpretation_is_quarantined_as_internal_failure(self):
        flow=self.workflow(model=FakeModel(QuestionPlan(mode='structured',root_concept='invented')))
        out=flow.ask('Synthetic unavailable knowledge')
        self.assertEqual(out['status'],'Planning failed');self.assertEqual(self.graph.calls,[]);self.assertEqual(flow.model.calls,2)
        rejected=flow.store.get('rejected_interpretation')
        self.assertEqual(rejected['status'],'quarantined_not_executed');self.assertEqual(rejected['proposed_plan']['root_concept'],'invented')
    def test_question_bounds(self):
        for q in ('','x'*4001):
            with self.assertRaises(ValueError):self.workflow().ask(q)
    def test_budget_rejects_before_model_request(self):
        with self.assertRaises(BudgetStop):self.workflow(budget_target='0.000001').ask('Synthetic counts')
        self.assertEqual(self.model.calls,0)
    def test_query_embedding_budget_and_cache(self):
        trace=QuestionStore(self.root,'qa-synthetic');budget=QuestionBudget(self.root)
        client=SimpleNamespace(embeddings=SimpleNamespace(create=lambda **k:SimpleNamespace(model='text-embedding-3-small',usage=SimpleNamespace(total_tokens=5),data=[SimpleNamespace(index=0,embedding=[1.0]+[0.0]*1535)])))
        first=budget.embedding('Synthetic document search',trace,client)
        with patch.object(client.embeddings,'create',side_effect=AssertionError('Must use cache')):
            self.assertEqual(budget.embedding('Synthetic document search',trace,client),first)
        self.assertEqual(budget.question_totals(trace.run_id)['embedding_requests'],1)
    def test_failed_embedding_blocks_further_spend(self):
        trace=QuestionStore(self.root,'qa-synthetic');budget=QuestionBudget(self.root)
        client=SimpleNamespace(embeddings=SimpleNamespace(create=lambda **k:(_ for _ in ()).throw(RuntimeError('Synthetic transport failure'))))
        with self.assertRaises(BudgetStop):budget.embedding('Synthetic search',trace,client)
        with self.assertRaises(BudgetStop):budget.embedding('Different search',trace,client)
        self.assertEqual(budget.totals()['unresolved'],1)
    def test_failed_connection_reservation_requires_explicit_recorded_review(self):
        budget=QuestionBudget(self.root)
        with self.assertRaises((ValueError,sqlite3.OperationalError)):budget.reserve_failed_connection('missing','Operator')
    def test_reviewed_connection_failure_retains_full_spending_ceiling(self):
        trace=QuestionStore(self.root,'qa-synthetic');budget=QuestionBudget(self.root,target='0.012')
        trace.event('error',operation='llm',request_id='synthetic-failure',error_type='OpenAIConnectionError')
        with connect(budget.path) as db:db.execute('INSERT INTO api_requests VALUES (?,?,?,?,?,?,?,?,?,?,?)',('synthetic-failure',trace.run_id,'A07','key','unknown','0.01',None,None,None,'synthetic',None))
        budget.reserve_failed_connection('synthetic-failure','Synthetic explicit operator review')
        self.assertEqual(budget.totals()['estimated_usd'],'0.01');self.assertEqual(budget.totals()['unresolved'],1)
        with self.assertRaises(BudgetStop):budget.invoke(self.model,[HumanMessage(content='Synthetic question')],{},10,trace)
        self.assertEqual(self.model.calls,0)


if __name__=='__main__':unittest.main()
