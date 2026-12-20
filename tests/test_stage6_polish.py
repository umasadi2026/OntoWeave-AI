"""Offline Stage 6 polish tests using actual saved publication and SQLite history."""
import json,unittest
from pathlib import Path
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
from ontoweave.ui_service import UIService
from ontoweave.ui_graph_styles import explorer_styles,explorer_layout,DOMAINS,SHAPES
from ontoweave.ui_workflow import historical_statuses,workflow_diagram

ROOT=Path(__file__).resolve().parents[1]

class SavedGraphService:
 """Read-only test adapter over the actual approved publication; no API clients."""
 def __init__(self):
  self.real=UIService(ROOT);version=json.loads((ROOT/'runtime/qa_plan_repair_verified_acceptance.json').read_text())['active_graph_version']
  self.material=json.loads((ROOT/'runtime/publications'/(version.split(':')[1]+'.json')).read_text(encoding='utf-8'));self.nodes={n['id']:n for n in self.material['nodes']};self.edges=self.material['edges'];self.neighbor_calls=[]
 def __getattr__(self,key):
  if key in ('ask','start_discovery','publish','publish_document_links','decide','review_continue','resume_discovery','resume_question'):raise AssertionError('No workflow/API/write operation in read-only visual tests')
  return getattr(self.real,key)
 def active(self):
  return dict(version=self.material['ontology']['version'],ontology=self.material['ontology'],stats=dict(nodes=len(self.nodes),instances=sum(n['kind']=='Entity' for n in self.nodes.values()),relationships=len(self.edges),document_links=sum(e['props']['kind']=='DOCUMENT_CLAIM_ASSOCIATION' for e in self.edges)))
 def check(self,version):assert version==self.active()['version']
 def graph_entities(self,version,concepts,sources,search='',limit=24):
  self.check(version)
  return [dict(id=n['id'],props=n['props']) for n in sorted(self.nodes.values(),key=lambda n:n['id']) if n['kind']=='Entity' and n['props']['concept_key'] in concepts and n['props']['source_id'] in sources and (not search or search.casefold() in n['props']['values_json'].casefold())][:limit]
 def graph_links(self,version,ids,roles):
  self.check(version)
  return [e for e in self.edges if e['start'] in ids and e['end'] in ids and e['props']['kind'] in ('INSTANCE_RELATION','DOCUMENT_CLAIM_ASSOCIATION') and e['props']['semantic_id'] in roles][:201]
 def neighbors(self,version,node,concepts,sources,roles):
  self.check(version);self.neighbor_calls.append(node);ids={e['end'] if e['start']==node else e['start'] for e in self.edges if node in (e['start'],e['end']) and e['props'].get('semantic_id') in roles and e['props']['kind'] in ('INSTANCE_RELATION','DOCUMENT_CLAIM_ASSOCIATION')}
  return [dict(id=i,props=self.nodes[i]['props']) for i in sorted(ids) if self.nodes[i]['kind']=='Entity' and self.nodes[i]['props']['concept_key'] in concepts and self.nodes[i]['props']['source_id'] in sources][:16]
 def node_evidence(self,version,node):
  self.check(version)
  return [dict(id=e['end'],props=self.nodes[e['end']]['props']) for e in self.edges if e['start']==node and e['props']['kind']=='SUPPORTED_BY'][:12]

class PolishStyleTests(unittest.TestCase):
 def test_readable_nodes_labels_and_category_shapes(self):
  for mode,size,font in [('Concept graph',80,18),('Entity instances',64,14)]:
   nodes,edges=explorer_styles(mode);groups=[s.dump() for s in nodes[:-1]]
   self.assertEqual({s['style']['shape'] for s in groups},set(SHAPES.values()))
   for group in groups:
    self.assertEqual(group['style']['width'],size);self.assertEqual(group['style']['font-size'],font);self.assertEqual(group['style']['label'],'data(name)');self.assertEqual(group['style']['text-wrap'],'wrap')
   self.assertEqual(edges[0].dump()['style']['target-arrow-shape'],'triangle');self.assertEqual(nodes[-1].dump()['selector'],'node:selected')
 def test_layout_fits_labels_without_changing_direction(self):
  concept=explorer_layout('Concept graph');entity=explorer_layout('Entity instances')
  self.assertEqual(concept['name'],'dagre');self.assertEqual(concept['rankDir'],'LR')
  for layout in (concept,entity):self.assertTrue(layout['fit']);self.assertTrue(layout['nodeDimensionsIncludeLabels']);self.assertFalse(layout['animate'])
  self.assertLess(entity['nodeRepulsion'],200000)
 def test_history_is_latest_recorded_not_current_checkpoint(self):
  events=[dict(agent_id='A01',timestamp='2026-01-01T01:00:00+00:00',event_type='status',payload='{"status":"Running"}'),dict(agent_id='A01',timestamp='2026-01-01T02:00:00+00:00',event_type='status',payload='{"status":"Review Required"}')]
  states=historical_statuses(events);self.assertEqual(states['A01']['status'],'Review Required')
  html=workflow_diagram(dict(status='Approved',created_at='2026-01-01'),events,[])
  self.assertIn('Current saved WF01 checkpoint: Approved',html);self.assertIn('Recorded: Review Required',html);self.assertIn('not live activity',html)
 def test_parallel_branches_and_separate_query_lane(self):
  html=workflow_diagram(dict(status='Review Required',created_at='2026-01-01'),[],[])
  branch=html.split('aria-label="Three parallel discovery branches"')[1].split('ow-discovery-join')[0]
  for agent in ('A02','A03','A04'):self.assertIn('<strong>'+agent+'</strong>',branch)
  self.assertNotIn('A07',branch);self.assertIn('Separate on-demand query workflow',html);self.assertIn('No saved question execution',html)
 def test_unrecorded_status_and_html_are_honest_and_escaped(self):
  html=workflow_diagram(dict(status='<script>x</script>',created_at='2026-01-01'),[],[])
  self.assertIn('No status in loaded event history',html);self.assertNotIn('<script>',html);self.assertIn('&lt;script&gt;',html)

class OfflineExplorerTests(unittest.TestCase):
 def setUp(self):self.svc=SavedGraphService();self.calls=[];self.event=None
 def component(self,*args,**kwargs):self.calls.append((args,kwargs));return self.event
 def app(self):
  app=AppTest.from_file(ROOT/'app.py',default_timeout=40);app.session_state['workspace']='Knowledge Graph Explorer';app.session_state['nav']='Knowledge Graph Explorer';return app.run()
 def test_real_concept_directions_and_interaction_contract_preserved(self):
  from ontoweave.ui_pages import semantic_model
  concepts,roles=semantic_model(self.svc.active())
  with patch('ontoweave.ui_pages.service',return_value=self.svc),patch('st_link_analysis.st_link_analysis',side_effect=self.component):
   app=self.app();self.assertFalse(app.exception);elements,config=self.calls[-1][0][0],self.calls[-1][1]
   self.assertEqual({n['data']['id'] for n in elements['nodes']},{c['id'] for c in concepts.values()})
   expected={r['id']:(concepts[r['from_concept']]['id'],concepts[r['to_concept']]['id']) for r in roles}
   for edge in elements['edges']:self.assertEqual((edge['data']['source'],edge['data']['target']),expected[edge['data']['id']])
   self.assertEqual(config['node_actions'],['expand']);self.assertEqual(config['events'][0].dump()['event_type'],'tap');self.assertEqual(config['height'],650)
   key=config['key'];app.run();self.assertFalse(app.exception);self.assertEqual(self.calls[-1][1]['key'],key)
 def test_selection_search_and_filters_use_actual_nodes(self):
  from ontoweave.ui_pages import semantic_model
  concepts,roles=semantic_model(self.svc.active());target=list(concepts.values())[-1]['id']
  with patch('ontoweave.ui_pages.service',return_value=self.svc),patch('st_link_analysis.st_link_analysis',side_effect=self.component):
   self.event=dict(action='inspect_node',data=dict(target_id=target,target_group='nodes'),timestamp=12345)
   app=self.app();self.assertFalse(app.exception);self.assertEqual(app.session_state['graph_inspect'],target)
   self.event=None
   next(t for t in app.text_input if t.label=='Search concepts or business identifiers').input(list(concepts.values())[0]['name']).run();self.assertFalse(app.exception)
   nodes=self.calls[-1][0][0]['nodes'];self.assertTrue(nodes);self.assertTrue(all(list(concepts.values())[0]['name'].casefold() in n['data']['name'].casefold() for n in nodes))
   next(t for t in app.text_input if t.label=='Search concepts or business identifiers').input('').run()
   next(m for m in app.multiselect if m.label=='Relationship roles').set_value([roles[0]['id']]).run();self.assertFalse(app.exception)
   self.assertEqual({e['data']['id'] for e in self.calls[-1][0][0]['edges']},{roles[0]['id']})
   next(m for m in app.multiselect if m.label=='Source filters').set_value(['S03']).run();self.assertFalse(app.exception)
   self.assertTrue(self.calls[-1][0][0]['nodes']);self.assertTrue(all(n['data']['label']=='Document' for n in self.calls[-1][0][0]['nodes']))
   node_id=self.calls[-1][0][0]['nodes'][0]['data']['id'];concept_key=next(key for key,info in concepts.items() if info['id']==node_id)
   next(m for m in app.multiselect if m.label=='Concept filters').set_value([concept_key]).run();self.assertFalse(app.exception)
   self.assertEqual({n['data']['id'] for n in self.calls[-1][0][0]['nodes']},{node_id})
 def test_entity_neighbors_remain_bounded_and_reset_works(self):
  with patch('ontoweave.ui_pages.service',return_value=self.svc),patch('st_link_analysis.st_link_analysis',side_effect=self.component):
   app=self.app();app.segmented_control[0].set_value('Entity instances').run();self.assertFalse(app.exception)
   before={n['data']['id'] for n in self.calls[-1][0][0]['nodes']};self.assertLessEqual(len(before),24)
   next(b for b in app.button if b.label=='Expand selected').click().run();self.assertFalse(app.exception);self.assertTrue(self.svc.neighbor_calls)
   after={n['data']['id'] for n in self.calls[-1][0][0]['nodes']};self.assertTrue(before<=after);self.assertLessEqual(len(after),80)
   self.assertTrue(all(n['data']['id'] in self.svc.nodes for n in self.calls[-1][0][0]['nodes']))
   next(b for b in app.button if b.label=='Reset view').click().run();self.assertFalse(app.exception);self.assertLessEqual(len(self.calls[-1][0][0]['nodes']),24)
 def test_discovery_diagram_uses_actual_status_and_a07_remains_navigation(self):
  with patch('ontoweave.ui_pages.service',return_value=self.svc):
   app=AppTest.from_file(ROOT/'app.py',default_timeout=40);app.session_state['workspace']='Agent Discovery Center';app.session_state['nav']='Agent Discovery Center';app.run();self.assertFalse(app.exception)
   markup='\n'.join(m.value for m in app.markdown)
   self.assertIn('Current saved WF01 checkpoint',markup);self.assertIn('Three parallel discovery branches',markup);self.assertIn('GraphRAG Intelligence',markup)
   self.assertEqual(len(next(s for s in app.selectbox if s.label=='Inspect agent').options),6)
   self.assertTrue(any(b.label=='Inspect question history' for b in app.button));app.run();self.assertFalse(app.exception)
