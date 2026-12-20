import json, unittest
from types import SimpleNamespace
from unittest.mock import patch
from ontoweave.qa_models import QuestionPlan, validate_plan, Measure, Filter
from ontoweave.qa_retrieval import retrieve, calculate
from ontoweave.graphrag_graph import render_answer, SYSTEM

class ConnectionTests(unittest.TestCase):
    def setUp(self):
        self.nodes={i:self.node(i,c) for i,c in [('a1','a'),('a2','a'),('b1','b'),('b2','b'),('c1','c')]}
        self.edges=[dict(id=i,start=s,end=t,props=dict(semantic_id=r)) for i,s,t,r in [('x','b1','a1','ba'),('y','b2','a1','ba'),('z','b1','c1','bc')]]
        self.catalog=dict(concepts={c:dict(name=c,properties=dict(amount=dict(type='decimal'),code=dict(type='text'))) for c in 'abc'},relations={r:dict(from_concept='b',to_concept=t,semantic_id=r) for r,t in [('ba','a'),('bc','c')]})
        self.k=SimpleNamespace(catalog=self.catalog,graph=SimpleNamespace(run=self.query),version='v',nodes={'e':dict(kind='Evidence',props=dict(locator_json='{}',content_json='{}',fingerprint='x',source_id='s'))},ontology=dict(limitations=[],exceptions=[],financial_policy={}))
        self.trace=SimpleNamespace(event=lambda *a,**k:None)
    def node(self,i,c):return dict(id=i,props=dict(concept_key=c,source_record_id=i,values_json=json.dumps(dict(amount='10',code=i)),locator_json='{}'))
    def query(self,op,**p):
        if op=='entities':return [n for n in self.nodes.values() if n['props']['concept_key']==p['concept']]
        if op=='links':return [e for e in self.edges if e['props']['semantic_id']==p['semantic'] and (e['start'] in p['ids'] or e['end'] in p['ids'])]
        if op=='entity_ids':return [self.nodes[i] for i in p['ids']]
        if op=='evidence':return [dict(entity=i,evidence='e') for i in p['ids']]
        raise AssertionError(op)
    def plan(self):return QuestionPlan(mode='structured',root_concept='a',additional_scopes=[dict(concept=c) for c in 'bc'],traversals=[dict(relation='ba',from_concept='b',to_concept='a'),dict(relation='bc',from_concept='b',to_concept='c')])
    def fetch(self,p=None):return retrieve(self.k,p or self.plan(),lambda _:self.fail('embedding called'),self.trace)
    def test_preselected_forest_accepted(self):validate_plan(self.plan(),self.catalog)
    def test_actual_cycle_rejected(self):
        p=self.plan();self.catalog['relations']['ac']=dict(from_concept='a',to_concept='c',semantic_id='ac');p.traversals.append(__import__('ontoweave.qa_models',fromlist=['Traversal']).Traversal(relation='ac',from_concept='a',to_concept='c'))
        with self.assertRaises(ValueError):validate_plan(p,self.catalog)
    def test_unapproved_role_rejected(self):
        p=self.plan();p.traversals[0].relation='unapproved'
        with self.assertRaises(ValueError):validate_plan(p,self.catalog)
    def test_wrong_endpoints_rejected(self):
        p=self.plan();p.traversals[0].to_concept='c'
        with self.assertRaises(ValueError):validate_plan(p,self.catalog)
    def test_same_intermediary_required(self):
        r=self.fetch();g=next(g for g in r['connections'] if g['to_concept']=='c')
        self.assertEqual(g['matched_paths'],1);self.assertEqual(g['examples'][0]['edge_ids'],['x','z'])
    def test_target_cohort_filters_preserved(self):
        p=self.plan();p.filters=[Filter(property='code',operator='eq',value='a2')]
        p=QuestionPlan.model_validate(p.model_dump());r=self.fetch(p)
        self.assertEqual(r['selections']['a'],[]);self.assertFalse(r['paths'] and any(e['id']=='x' for e in r['paths']))
    def test_path_bound_fails_closed(self):
        with patch('ontoweave.qa_retrieval.MAX_CONNECTION_PATHS',0):
            with self.assertRaises(ValueError):self.fetch()
    def test_financial_grain_not_join_rows(self):
        p=self.plan();p.measures=[Measure(concept='a',operation='sum',property='amount')]
        self.assertEqual(self.fetch(p)['calculations'][0]['value'],'10')
    def test_snapshot_no_dates_and_grounded_explanation(self):
        p=self.plan();a=render_answer('Describe connections',p,self.fetch(),self.k)
        self.assertEqual(a['status'],'Answered');self.assertIn('complete approved paths',a['answer']);self.assertIn('Do not demand a date range',SYSTEM)
    def test_depth_bound_including_preselected_target(self):
        catalog=dict(concepts={c:dict(properties={}) for c in 'abcdef'},relations={str(i):dict(from_concept=a,to_concept=b) for i,(a,b) in enumerate(zip('abcde','bcdef'))})
        p=QuestionPlan(mode='structured',root_concept='a',additional_scopes=[dict(concept='f')],traversals=[dict(relation=str(i),from_concept=a,to_concept=b) for i,(a,b) in enumerate(zip('abcde','bcdef'))])
        with self.assertRaises(ValueError):validate_plan(p,catalog)
