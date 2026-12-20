"""Generic offline normalization tests; no business-specific mappings or API calls."""
import unittest,json
from ontoweave.qa_models import QuestionPlan,validate_plan
from ontoweave.graphrag_graph import render_answer
import test_qa_connection_scopes as fixtures

class ScopeNormalizationTests(unittest.TestCase):
 def setUp(self):
  self.fixture=fixtures.ConnectionTests();self.fixture.setUp();self.catalog=self.fixture.catalog
 def plan(self,first=None,second=None):
  return QuestionPlan(mode='structured',root_concept='a',filters=first or [],additional_scopes=[dict(concept='a',filters=second or [])])
 def test_identical_reference_collapses(self):
  f=dict(property='code',operator='eq',value='a1');p=validate_plan(self.plan([f],[f]),self.catalog)
  self.assertFalse(p.additional_scopes);self.assertEqual(len(p.filters),1)
 def test_compatible_filters_are_conjoined(self):
  p=validate_plan(self.plan([dict(property='code',operator='eq',value='a1')],[dict(property='amount',operator='gte',value='5')]),self.catalog)
  self.assertEqual(len(p.filters),2);r=self.fixture.fetch(p);self.assertEqual([n['id'] for n in r['selections']['a']],['a1'])
 def test_conflicting_equalities_rejected(self):
  with self.assertRaises(ValueError):validate_plan(self.plan([dict(property='code',operator='eq',value='a1')],[dict(property='code',operator='eq',value='a2')]),self.catalog)
 def test_equality_exclusion_conflict_rejected(self):
  with self.assertRaises(ValueError):validate_plan(self.plan([dict(property='code',operator='eq',value='a1')],[dict(property='code',operator='ne',value='a1')]),self.catalog)
 def test_compatible_and_conflicting_bounds(self):
  p=self.plan([dict(property='amount',operator='gte',value='5')],[dict(property='amount',operator='lte',value='15')]);self.assertEqual(len(validate_plan(p,self.catalog).filters),2)
  p.additional_scopes[0].filters[0].value='4'
  with self.assertRaises(ValueError):validate_plan(p,self.catalog)
 def test_missing_conflict_rejected(self):
  with self.assertRaises(ValueError):validate_plan(self.plan([dict(property='code',operator='is_missing')],[dict(property='code',operator='eq',value='a1')]),self.catalog)
 def test_unsupported_property_not_erased(self):
  with self.assertRaises(ValueError):validate_plan(self.plan([], [dict(property='invented',operator='eq',value='x')]),self.catalog)
 def test_relationships_and_original_input_preserved(self):
  p=self.fixture.plan();p.additional_scopes[1].concept='a';before=p.model_dump();out=validate_plan(p,self.catalog)
  self.assertEqual(p.model_dump(),before);self.assertEqual(out.traversals,p.traversals)
 def test_equivalent_paraphrase_plans_same_retrieval(self):
  f=dict(property='code',operator='eq',value='a1');p=validate_plan(self.plan([f],[f]),self.catalog)
  single=QuestionPlan(mode='structured',root_concept='a',filters=[f]);a=self.fixture.fetch(p);b=self.fixture.fetch(single)
  self.assertEqual(a,b)
  one=render_answer('Describe the selected record',p,a,self.fixture.k);two=render_answer('What does this record report?',single,b,self.fixture.k)
  self.assertEqual(one['answer'],two['answer']);self.assertEqual(one['citations'],two['citations'])

 def test_decimal_equivalence_preserves_both_values(self):
  p=validate_plan(self.plan([dict(property='amount',operator='eq',value='10.0')],[dict(property='amount',operator='eq',value='10.00')]),self.catalog)
  self.assertEqual(len(p.filters),2);self.assertEqual(len(self.fixture.fetch(p)['selections']['a']),2)
 def test_casefold_contains_is_compatible(self):
  p=validate_plan(self.plan([dict(property='code',operator='eq',value='a1')],[dict(property='code',operator='contains',value='A')]),self.catalog)
  self.assertEqual(len(self.fixture.fetch(p)['selections']['a']),1)
 def test_compatible_date_bounds_and_conflict(self):
  p=self.plan([dict(property='code',operator='date_gte',value='2026-01-01T10:00:00')],[dict(property='code',operator='date_lte',value='20260102')])
  self.assertEqual(len(validate_plan(p,self.catalog).filters),2)
  p.additional_scopes[0].filters[0].value='2025-12-31'
  with self.assertRaises(ValueError):validate_plan(p,self.catalog)
