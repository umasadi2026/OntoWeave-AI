"""A06 approval-gated compilation, staged graph publication and safe activation."""
import json,time
from pathlib import Path
from ontoweave.publication_plan import compile_publication,approved_input,PUBLISHER_VERSION
from ontoweave.publication_graph import GraphPublisher
from ontoweave.publication_embeddings import EmbeddingBudget,live_embeddings_client
from ontoweave.repository import connect
from ontoweave.discovery_store import DiscoveryStore
from ontoweave.contracts import now


def immutable_json(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():
        if json.loads(path.read_text(encoding='utf-8'))!=value:raise ValueError('Versioned publication artifact was changed')
    else:
        temporary=path.with_suffix('.tmp');temporary.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8');temporary.replace(path)


class OntologyPublisher:
    def __init__(self,root,*,graph=None,client=None,revision=PUBLISHER_VERSION):
        self.root=Path(root).resolve();self.graph=graph;self.client=client;self.revision=revision
        self.budget=EmbeddingBudget(self.root);self.path=self.root/'runtime/publications.sqlite3'
        with connect(self.path) as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS publication_builds(version TEXT PRIMARY KEY,thread_id TEXT NOT NULL,approval_id TEXT NOT NULL,
                    proposal_hash TEXT NOT NULL,content_hash TEXT NOT NULL,status TEXT NOT NULL,report TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS publication_events(event_id INTEGER PRIMARY KEY,version TEXT NOT NULL,event_type TEXT NOT NULL,payload TEXT NOT NULL,timestamp TEXT NOT NULL);
            ''')

    def prepare(self,thread):
        material=compile_publication(self.root,thread,revision=self.revision);version=material['ontology']['version'];suffix=version.split(':')[1]
        folder=self.root/'runtime/ontologies'
        immutable_json(folder/(suffix+'.json'),material['ontology'])
        immutable_json(self.root/'runtime/publications'/(suffix+'.json'),material)
        return material

    def event(self,version,kind,**payload):
        with connect(self.path) as db:db.execute('INSERT INTO publication_events(version,event_type,payload,timestamp) VALUES (?,?,?,?)',(version,kind,json.dumps(payload),now()))

    def publish(self,thread,*,before_activation=None):
        started=time.monotonic();material=self.prepare(thread);ontology=material['ontology'];version=ontology['version']
        log=DiscoveryStore(self.root,ontology['run_id'],'A06');log.event('status',status='Running',publication_version=version)
        graph=self.graph or GraphPublisher(self.root);previous=None
        report=dict(version=version,proposal_version=4,proposal_hash=ontology['proposal_hash'],approval_id=ontology['approval']['decision_id'],content_hash=material['content_hash'])
        with connect(self.path) as db:db.execute('INSERT INTO publication_builds VALUES (?,?,?,?,?,?,?) ON CONFLICT(version) DO UPDATE SET status=excluded.status',
            (version,thread,report['approval_id'],report['proposal_hash'],material['content_hash'],'Running',json.dumps(report)))
        try:
            previous=graph.active();report['previous_active']=previous
            report['index']=graph.preflight(version)
            self.event(version,'preflight',index=report['index']['index'])
            client=self.client or live_embeddings_client(self.root)
            texts=[c['text'] for c in material['chunks']]
            if not texts:raise ValueError('No approved document evidence is available for required vector validation')
            all_vectors=[]
            for start in range(0,len(texts),32):all_vectors.extend(self.budget.embed(texts[start:start+32],version,client))
            vectors={c['id']:v for c,v in zip(material['chunks'],all_vectors)}
            if previous!=version:graph.stage(material,vectors)
            report['integrity']=graph.validate(material,vectors)
            self_hits=graph.retrieve(version,all_vectors[0],5,require_active=False)
            if not any(r['id']==material['chunks'][0]['id'] for r in self_hits):raise ValueError('Actual vector self-retrieval did not find the original chunk')
            query=material['chunks'][0]['text'][:700]
            query_vector=self.budget.embed([query],version,client)[0]
            query_hits=graph.retrieve(version,query_vector,5,require_active=False)
            if not any(r['evidence_id']==material['chunks'][0]['evidence_id'] for r in query_hits):raise ValueError('Actual query embedding did not retrieve its source page')
            allowed={c['id'] for c in material['chunks']}
            if any(r['id'] not in allowed or r['evidence_id'] not in ontology['provenance']['evidence'].values() for r in query_hits):raise ValueError('Vector retrieval crossed approved evidence/version boundary')
            report['retrieval']=dict(query=query,query_source='excerpt_of_actual_approved_source_evidence',self_match=True,hits=query_hits)
            approved_input(self.root,thread)  # Recheck source snapshot, approval and registry validity immediately before activation.
            if before_activation:before_activation()  # Test seam; no CLI exposes this hook.
            graph.activate(material,vectors,previous)
            report.update(status='Completed',elapsed_seconds=time.monotonic()-started,usage=self.budget.totals(),active_version=version,
                ontology_path='runtime/ontologies/'+version.split(':')[1]+'.json',graph_manifest_path='runtime/publications/'+version.split(':')[1]+'.json')
            with connect(self.path) as db:db.execute('UPDATE publication_builds SET status=?,report=? WHERE version=?',('Completed',json.dumps(report),version))
            self.event(version,'activated',elapsed_seconds=report['elapsed_seconds'],nodes=report['integrity']['nodes'],relationships=report['integrity']['relationships'])
            log.event('status',status='Completed',publication_version=version,elapsed_seconds=report['elapsed_seconds'],embedding_usage=report['usage'])
            return report
        except Exception as exc:
            report.update(status='Failed',error_type=type(exc).__name__,previous_active=previous,usage=self.budget.totals())
            with connect(self.path) as db:db.execute('UPDATE publication_builds SET status=?,report=? WHERE version=?',('Failed',json.dumps(report),version))
            self.event(version,'failed',error_type=type(exc).__name__);log.event('status',status='Failed',error_type=type(exc).__name__)
            raise
        finally:
            if self.graph is None:graph.close()
