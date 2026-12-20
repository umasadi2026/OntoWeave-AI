"""Actual approved publication adapter for offline A07 validation (no API clients)."""
import copy,json
from pathlib import Path
from ontoweave.sources import stable_id
from ontoweave.qa_retrieval import ActiveKnowledge

ROOT=Path(__file__).resolve().parents[1]

class SnapshotGraph:
 def __init__(self,material=None):
  version=json.loads((ROOT/'runtime/qa_plan_repair_verified_acceptance.json').read_text())['active_graph_version']
  self.material=copy.deepcopy(material) if material else json.loads((ROOT/'runtime/publications'/(version.split(':')[1]+'.json')).read_text(encoding='utf-8'))
  body=dict(self.material);digest=body.pop('content_hash');assert stable_id('compiled_content',body)==digest
  self.version=self.material['ontology']['version'];self.nodes={n['id']:n for n in self.material['nodes']};self.calls=[]
 def active(self):return dict(version=self.version,hash=self.material['content_hash'])
 def run(self,operation,**params):
  self.calls.append((operation,params));assert params['version']==self.version
  ids=set(params.get('ids',[]));limit=params['limit']
  if operation=='entities':rows=[dict(id=n['id'],props=copy.deepcopy(n['props'])) for n in self.nodes.values() if n['kind']=='Entity' and n['props']['concept_key']==params['concept']]
  elif operation=='entity_ids':rows=[dict(id=n['id'],props=copy.deepcopy(n['props'])) for n in self.nodes.values() if n['kind']=='Entity' and n['id'] in ids]
  elif operation=='links':rows=[copy.deepcopy(e) for e in self.material['edges'] if e['props']['kind'] in ('INSTANCE_RELATION','DOCUMENT_CLAIM_ASSOCIATION') and e['props']['semantic_id']==params['semantic'] and (e['start'] in ids or e['end'] in ids)]
  elif operation=='evidence':rows=[dict(entity=e['start'],evidence=e['end']) for e in self.material['edges'] if e['start'] in ids and e['props']['kind']=='SUPPORTED_BY']
  else:raise AssertionError('Only the existing fixed read templates are allowed')
  return sorted(rows,key=lambda row:row.get('id',str(row)))[:limit]
 def vector(self,*args):raise AssertionError('No vector/API call in complete offline source scans')
 def close(self):pass

class SnapshotKnowledge:
 def __init__(self,root,graph):
  self.root=ROOT;self.graph=graph;self.material=graph.material;self.ontology=self.material['ontology'];self.version=graph.version;self.nodes=graph.nodes
  self.validate_authority();self.catalog=ActiveKnowledge.make_catalog(self)
 def validate_authority(self):ActiveKnowledge.validate_authority(self)

class Trace:
 def __init__(self):self.events=[]
 def event(self,kind,**kwargs):self.events.append(dict(kind=kind,**kwargs))

def no_api(_):raise AssertionError('No paid call or embedding is authorized')
