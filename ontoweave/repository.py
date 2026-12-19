"""Durable TS01 storage and empty, separate trusted registries."""
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from ontoweave.contracts import (SourceAsset, AttributeMetadata, EvidenceRecord,
    RelationshipCandidate, SemanticCandidate, KnowledgeException, now)

MODELS = {model.__name__: (model, key) for model, key in [
    (SourceAsset, "asset_id"), (AttributeMetadata, "attribute_id"),
    (EvidenceRecord, "evidence_id"), (RelationshipCandidate, "relationship_id"),
    (SemanticCandidate, "candidate_id"), (KnowledgeException, "exception_id")]}
REGISTRIES = ("golden_entities", "trusted_semantics", "validated_findings")


@contextmanager
def connect(path):
    connection = sqlite3.connect(path, timeout=30)
    try:
        connection.execute("PRAGMA foreign_keys=ON")
        with connection:
            yield connection
    finally:
        connection.close()


class Repository:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with connect(path) as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS source_registry(source_id TEXT PRIMARY KEY,
                  source_type TEXT NOT NULL, registered_path TEXT NOT NULL UNIQUE);
                CREATE TABLE IF NOT EXISTS snapshots(snapshot_id TEXT PRIMARY KEY, payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS runs(run_id TEXT PRIMARY KEY,
                  snapshot_id TEXT NOT NULL REFERENCES snapshots(snapshot_id), created_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS records(run_id TEXT NOT NULL REFERENCES runs(run_id),
                  record_id TEXT NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL,
                  PRIMARY KEY(run_id,record_id));
                CREATE TABLE IF NOT EXISTS record_links(run_id TEXT NOT NULL, record_id TEXT NOT NULL,
                  target_id TEXT NOT NULL, PRIMARY KEY(run_id,record_id,target_id),
                  FOREIGN KEY(run_id,record_id) REFERENCES records(run_id,record_id),
                  FOREIGN KEY(run_id,target_id) REFERENCES records(run_id,record_id));
            ''')

    def start_run(self, run_id, snapshot_id, inventory):
        payload = json.dumps(inventory, sort_keys=True)
        with connect(self.path) as db:
            existing = db.execute("SELECT payload FROM snapshots WHERE snapshot_id=?", (snapshot_id,)).fetchone()
            if existing and existing[0] != payload:
                raise ValueError("Snapshot identity collision")
            db.execute("INSERT OR IGNORE INTO snapshots VALUES (?,?)", (snapshot_id, payload))
            db.execute("INSERT INTO runs VALUES (?,?,?)", (run_id, snapshot_id, now()))

    def put(self, record):
        kind = type(record).__name__
        if kind not in MODELS:
            raise ValueError("Unsupported metadata record")
        model, key = MODELS[kind]
        record = model.model_validate(record.model_dump())
        record_id = getattr(record, key)
        if not record_id.startswith(kind + ":"):
            raise ValueError("Expected namespaced record ID")
        links = list(getattr(record, "evidence_ids", []))
        for field in ("asset_id", "from_reference", "to_reference"):
            if hasattr(record, field) and field != key:
                links.append(getattr(record, field))
        links += getattr(record, "source_references", []) + getattr(record, "affected_references", [])
        payload = record.model_dump_json()
        with connect(self.path) as db:
            for target in links:
                row = db.execute("SELECT kind,payload FROM records WHERE run_id=? AND record_id=?",
                                 (record.run_id, target)).fetchone()
                if not row:
                    raise ValueError("Missing referenced record: " + target)
                if target in getattr(record, "evidence_ids", []) and row[0] != "EvidenceRecord":
                    raise ValueError("Evidence reference must resolve to evidence")
                if target == getattr(record, "asset_id", None):
                    asset = SourceAsset.model_validate_json(row[1])
                    if isinstance(record, EvidenceRecord) and (record.source_id != asset.source_id or record.fingerprint != asset.fingerprint):
                        raise ValueError("Evidence source/fingerprint differs from asset")
                    if isinstance(record, EvidenceRecord) and record.locator.path != asset.source_location:
                        raise ValueError("Evidence locator differs from asset location")
            old = db.execute("SELECT payload FROM records WHERE run_id=? AND record_id=?", (record.run_id, record_id)).fetchone()
            if old and old[0] != payload:
                raise ValueError("Records are immutable; create a new version ID")
            db.execute("INSERT OR IGNORE INTO records VALUES (?,?,?,?)", (record.run_id, record_id, kind, payload))
            for target in set(links):
                db.execute("INSERT OR IGNORE INTO record_links VALUES (?,?,?)", (record.run_id, record_id, target))

    def get(self, run_id, record_id):
        with connect(self.path) as db:
            row = db.execute("SELECT kind,payload FROM records WHERE run_id=? AND record_id=?", (run_id, record_id)).fetchone()
        if row is None:
            raise KeyError(record_id)
        return MODELS[row[0]][0].model_validate_json(row[1])

    def ensure_asset(self, record: SourceAsset):
        """Atomically share physical observations across independent discovery branches."""
        with connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            old = db.execute('SELECT payload FROM records WHERE run_id=? AND record_id=?',
                             (record.run_id,record.asset_id)).fetchone()
            if old:
                existing = SourceAsset.model_validate_json(old[0])
                expected = record.model_dump(exclude={'discovery_timestamp'})
                if existing.model_dump(exclude={'discovery_timestamp'}) != expected:
                    raise ValueError('Conflicting source asset observation')
                return existing
            db.execute('INSERT INTO records VALUES (?,?,?,?)',
                       (record.run_id,record.asset_id,'SourceAsset',record.model_dump_json()))
            return record


def initialize_registries(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as db:
        for table in REGISTRIES:
            db.execute(f'''CREATE TABLE IF NOT EXISTS {table} (
                stable_id TEXT NOT NULL, version INTEGER NOT NULL CHECK(version >= 1),
                source_references TEXT NOT NULL, evidence_ids TEXT NOT NULL,
                rationale TEXT NOT NULL, scope TEXT NOT NULL, snapshot_id TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('approved','needs_review','revoked')),
                reviewer TEXT NOT NULL, review_time TEXT NOT NULL, approval_id TEXT NOT NULL,
                candidate_version TEXT NOT NULL, payload TEXT NOT NULL,
                PRIMARY KEY(stable_id,version))''')
