"""Controlled Neo4j publication; immutable versions, exact validation and CAS activation."""
import json,logging,re
from pathlib import Path
from urllib.parse import urlparse
from dotenv import dotenv_values
from neo4j import GraphDatabase
from ontoweave.publication_plan import APP,DIMENSIONS
from ontoweave.sources import stable_id


class GraphPublisher:
    def __init__(self,root,*,driver=None,database=None,app=APP):
        self.app=app
        if driver is None:
            settings=dotenv_values(Path(root)/'.env');uri=settings.get('NEO4J_URI','')
            if urlparse(uri).hostname not in ('localhost','127.0.0.1','::1'):raise ValueError('Publication is restricted to the configured local Neo4j server')
            self.database=settings.get('NEO4J_DATABASE')
            if not self.database or self.database=='system':raise ValueError('A dedicated configured graph database is required')
            logger=logging.getLogger('neo4j');logger.addHandler(logging.NullHandler());logger.propagate=False
            self.driver=GraphDatabase.driver(uri,auth=(settings.get('NEO4J_USERNAME'),settings.get('NEO4J_PASSWORD')),max_transaction_retry_time=0,connection_timeout=10)
        else:self.driver,self.database=driver,database

    def close(self):self.driver.close()

    def identity(self,version):
        suffix=stable_id('index_namespace',self.app,version).split(':')[1][:16]
        if not re.fullmatch('[0-9a-f]{16}',suffix):raise ValueError('Invalid index identifier')
        return 'ow_vec_'+suffix,'OWChunk_'+suffix

    def preflight(self,version):
        self.driver.verify_connectivity()
        index,label=self.identity(version)
        with self.driver.session(database=self.database) as session:
            components=session.run('CALL dbms.components() YIELD name,versions,edition RETURN name,versions,edition').data()
            available=session.run("SHOW PROCEDURES YIELD name WHERE name IN ['db.index.vector.queryNodes','db.awaitIndex'] RETURN name").data()
            if len(available)!=2:raise ValueError('Required vector procedures are unavailable')
            session.run('CREATE CONSTRAINT ow_node_identity IF NOT EXISTS FOR (n:OWNode) REQUIRE (n.app,n.version,n.id) IS UNIQUE').consume()
            session.run('CREATE CONSTRAINT ow_control_name IF NOT EXISTS FOR (n:OWControl) REQUIRE n.name IS UNIQUE').consume()
            # Identifiers are generated only from trusted fixed prefixes and hexadecimal hashes.
            session.run('CREATE VECTOR INDEX '+index+' IF NOT EXISTS FOR (n:'+label+') ON n.embedding OPTIONS {indexConfig: {`vector.dimensions`: 1536, `vector.similarity_function`: "cosine"}}').consume()
            session.run('CALL db.awaitIndex($name,60)',name=index).consume()
            metadata=session.run('SHOW INDEXES YIELD name,state,labelsOrTypes,properties,options WHERE name=$name RETURN name,state,labelsOrTypes,properties,options',name=index).single()
            config=metadata['options']['indexConfig']
            if metadata['state']!='ONLINE' or metadata['labelsOrTypes']!=[label] or metadata['properties']!=['embedding'] or config.get('vector.dimensions')!=DIMENSIONS or str(config.get('vector.similarity_function')).lower()!='cosine':
                raise ValueError('Vector index configuration does not match embedding compatibility')
        return dict(server=components,index=index,label=label,dimensions=DIMENSIONS,state='ONLINE')

    def active(self):
        with self.driver.session(database=self.database) as session:
            row=session.run('MATCH (c:OWControl {name:$app}) RETURN c.active_version AS version',app=self.app).single()
        return row['version'] if row else None

    def payloads(self,material,vectors):
        ontology=material['ontology'];version=ontology['version'];_,label=self.identity(version)
        common=dict(app=self.app,version=version,approval_id=ontology['approval']['decision_id'],snapshot_id=ontology['snapshot_id'],proposal_version=4)
        nodes=[]
        for n in material['nodes']:
            props=dict(n['props'],**common,id=n['id'])
            if n['kind']=='Chunk':props['embedding']=vectors[n['id']]
            nodes.append(dict(id=n['id'],kind=n['kind'],props=props))
        edges=[dict(e,props=dict(e['props'],**common,id=e['id'])) for e in material['edges']]
        return nodes,edges,label

    def stage(self,material,vectors):
        version=material['ontology']['version'];nodes,edges,label=self.payloads(material,vectors)
        with self.driver.session(database=self.database) as session:
            with session.begin_transaction(timeout=120) as tx:
                for start in range(0,len(nodes),200):
                    tx.run('UNWIND $rows AS row MERGE (n:OWNode {app:$app,version:$version,id:row.id}) SET n += row.props',rows=nodes[start:start+200],app=self.app,version=version).consume()
                tx.run('MATCH (n:OWNode {app:$app,version:$version}) WHERE n.kind="Chunk" SET n:OWChunk:'+label,app=self.app,version=version).consume()
                for start in range(0,len(edges),200):
                    tx.run('UNWIND $rows AS row MATCH (a:OWNode {app:$app,version:$version,id:row.start}), (b:OWNode {app:$app,version:$version,id:row.end}) MERGE (a)-[r:OW_LINK {app:$app,version:$version,id:row.id}]->(b) SET r += row.props',rows=edges[start:start+200],app=self.app,version=version).consume()
                tx.commit()

    def _validate(self,tx,material,vectors):
        version=material['ontology']['version'];nodes,edges,label=self.payloads(material,vectors)
        expected_nodes={n['id']:n['props'] for n in nodes};expected_edges={e['id']:(e['start'],e['end'],e['props']) for e in edges}
        node_rows=list(tx.run('MATCH (n:OWNode {app:$app,version:$version}) RETURN n.id AS id,properties(n) AS props',app=self.app,version=version))
        edge_rows=list(tx.run('MATCH (a)-[r:OW_LINK {app:$app,version:$version}]->(b) RETURN r.id AS id,a.id AS start,b.id AS end,a.app AS start_app,a.version AS start_version,b.app AS end_app,b.version AS end_version,properties(r) AS props',app=self.app,version=version))
        if any((r['start_app'],r['start_version'],r['end_app'],r['end_version'])!=(self.app,version,self.app,version) for r in edge_rows):
            raise ValueError('Relationship endpoints cross the application/version boundary')
        actual_nodes={r['id']:dict(r['props']) for r in node_rows}
        actual_edges={r['id']:(r['start'],r['end'],dict(r['props'])) for r in edge_rows}
        if len(node_rows)!=len(expected_nodes) or len(edge_rows)!=len(expected_edges) or actual_nodes!=expected_nodes or actual_edges!=expected_edges:
            raise ValueError('Persisted graph differs from the exact approved compiled manifest')
        return dict(nodes=len(nodes),relationships=len(edges),chunks=sum(n['kind']=='Chunk' for n in nodes),entity_instances=sum(n['kind']=='Entity' for n in nodes),manifest_match=True)

    def validate(self,material,vectors):
        with self.driver.session(database=self.database) as session:
            with session.begin_transaction(timeout=60) as tx:return self._validate(tx,material,vectors)

    def retrieve(self,version,vector,k=5,*,require_active=True):
        if require_active and self.active()!=version:raise ValueError('Retrieval is restricted to the active publication')
        if not 1<=k<=20:raise ValueError('Vector result limit must be 1..20')
        index,_=self.identity(version)
        with self.driver.session(database=self.database) as session:
            rows=session.run('CALL db.index.vector.queryNodes($index,$k,$vector) YIELD node,score WHERE node.app=$app AND node.version=$version RETURN node.id AS id,node.evidence_id AS evidence_id,node.locator_json AS locator_json,node.text AS text,score ORDER BY score DESC',index=index,k=k,vector=vector,app=self.app,version=version).data()
        return [dict(r,locator=json.loads(r['locator_json'])) for r in rows]

    def activate(self,material,vectors,previous):
        version=material['ontology']['version']
        with self.driver.session(database=self.database) as session:
            with session.begin_transaction(timeout=120) as tx:
                # Acquire the application-control write lock before validation/CAS.
                tx.run('MERGE (c:OWControl {name:$app}) SET c.lock_revision=coalesce(c.lock_revision,0)+1',app=self.app).consume()
                self._validate(tx,material,vectors)
                row=tx.run('MATCH (c:OWControl {name:$app}) WHERE c.active_version=$previous OR (c.active_version IS NULL AND $previous IS NULL) SET c.active_version=$version,c.content_hash=$hash,c.approval_id=$approval RETURN c.active_version AS version',app=self.app,previous=previous,version=version,hash=material['content_hash'],approval=material['ontology']['approval']['decision_id']).single()
                if not row:raise ValueError('Active graph changed concurrently; activation refused')
                tx.commit()
        return version
