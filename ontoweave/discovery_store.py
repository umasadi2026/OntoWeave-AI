"""Stage 2 evidence writer and durable execution events (no trust writes)."""
import json
import time
from ontoweave.contracts import SourceAsset, EvidenceRecord, KnowledgeException, now
from ontoweave.repository import Repository, connect
from ontoweave.sources import stable_id


class DiscoveryStore:
    def __init__(self, root, run_id, agent_id):
        self.root, self.run_id, self.agent_id = root, run_id, agent_id
        self.repo = Repository(root / 'runtime/metadata.sqlite3')
        self.started = time.monotonic()
        self.refs = {}
        self.evidence = {}
        with connect(self.repo.path) as db:
            db.execute('''CREATE TABLE IF NOT EXISTS execution_events (
                event_id INTEGER PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(run_id),
                agent_id TEXT NOT NULL, timestamp TEXT NOT NULL, elapsed_seconds REAL NOT NULL,
                event_type TEXT NOT NULL, payload TEXT NOT NULL)''')
            db.execute('''CREATE TABLE IF NOT EXISTS evidence_aliases (
                run_id TEXT NOT NULL, agent_id TEXT NOT NULL, alias TEXT NOT NULL,
                evidence_id TEXT NOT NULL, PRIMARY KEY(run_id,agent_id,alias),
                FOREIGN KEY(run_id,evidence_id) REFERENCES records(run_id,record_id))''')

    def event(self, event_type, **payload):
        # Callers log safe operational summaries, never exception text or credentials.
        with connect(self.repo.path) as db:
            db.execute('INSERT INTO execution_events(run_id,agent_id,timestamp,elapsed_seconds,event_type,payload) VALUES (?,?,?,?,?,?)',
                (self.run_id, self.agent_id, now(), time.monotonic()-self.started, event_type, json.dumps(payload)))

    def asset(self, key, source_id, path, fingerprint, physical_type, count=None):
        record = SourceAsset(run_id=self.run_id,
            asset_id=stable_id('SourceAsset', source_id, path, fingerprint, key),
            source_id=source_id, physical_name=key, physical_type=physical_type,
            source_location=path, fingerprint=fingerprint, record_count=count)
        try:
            existing=self.repo.get(self.run_id,record.asset_id)
        except KeyError:
            self.repo.put(record)
        else:
            if existing.source_location!=record.source_location or existing.fingerprint!=record.fingerprint:
                raise ValueError('Asset identity conflict')
            record=existing
        self.refs[key] = record.asset_id
        return record

    def observe(self, label, asset, locator, content, method):
        record = EvidenceRecord(run_id=self.run_id,
            evidence_id=stable_id('EvidenceRecord', self.agent_id, asset.asset_id, label, locator, content),
            agent_id=self.agent_id, source_id=asset.source_id, asset_id=asset.asset_id,
            evidence_type=label.split(':')[0], locator=locator, observed_content=content,
            extraction_method=method, fingerprint=asset.fingerprint)
        for tag,existing in self.evidence.items():
            if existing.evidence_id==record.evidence_id:
                return tag
        try:
            record=self.repo.get(self.run_id,record.evidence_id)
        except KeyError:
            self.repo.put(record)
        with connect(self.repo.path) as db:
            db.execute('BEGIN IMMEDIATE')
            existing = db.execute('SELECT alias FROM evidence_aliases WHERE run_id=? AND agent_id=? AND evidence_id=?',
                (self.run_id,self.agent_id,record.evidence_id)).fetchone()
            if existing:
                tag = existing[0]
            else:
                number = db.execute('SELECT coalesce(max(CAST(substr(alias,2) AS INTEGER)),0)+1 FROM evidence_aliases WHERE run_id=? AND agent_id=?',
                    (self.run_id,self.agent_id)).fetchone()[0]
                tag = 'e' + str(number)
                db.execute('INSERT INTO evidence_aliases VALUES (?,?,?,?)',(self.run_id,self.agent_id,tag,record.evidence_id))
        self.evidence[tag] = record
        return tag

    def bind_alias(self, tag, evidence_id):
        with connect(self.repo.path) as db:
            old=db.execute('SELECT evidence_id FROM evidence_aliases WHERE run_id=? AND agent_id=? AND alias=?',
                (self.run_id,self.agent_id,tag)).fetchone()
            if old and old[0]!=evidence_id: raise ValueError('Evidence alias identity conflict')
            db.execute('INSERT OR IGNORE INTO evidence_aliases VALUES (?,?,?,?)',
                (self.run_id,self.agent_id,tag,evidence_id))

    def exception(self, description, refs, tags, exception_type='coverage'):
        self.repo.put(KnowledgeException(run_id=self.run_id,
            exception_id=stable_id('KnowledgeException', self.agent_id, exception_type, description, refs, tags),
            exception_type=exception_type, description=description,
            affected_references=refs, evidence_ids=[self.evidence[t].evidence_id for t in tags],
            recommended_action='Human review or a targeted source investigation; do not treat as approved'))

    def counts(self):
        with connect(self.repo.path) as db:
            return dict(db.execute('SELECT kind,count(*) FROM records WHERE run_id=? GROUP BY kind', (self.run_id,)))
