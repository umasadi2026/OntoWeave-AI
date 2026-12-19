"""Append-only discovery validation/lifecycle; never approval or trusted knowledge."""
import json
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from ontoweave.contracts import EvidenceRecord, RelationshipCandidate, SemanticCandidate, now
from ontoweave.discovery_validation import VERSION, InvalidDiscovery, validated_field, validate_relationship, validate_finding
from ontoweave.repository import Repository, MODELS, connect
from ontoweave.sources import Sources, stable_id


class DiscoveryGovernance:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.repo = Repository(self.root / 'runtime/metadata.sqlite3')
        with connect(self.repo.path) as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS discovery_dispositions (
                    event_id INTEGER PRIMARY KEY, run_id TEXT NOT NULL, record_id TEXT NOT NULL,
                    state TEXT NOT NULL CHECK(state IN ('eligible','quarantined','rejected','superseded','open','resolved')),
                    reason TEXT NOT NULL, details TEXT NOT NULL, subject_hash TEXT NOT NULL,
                    policy_version TEXT NOT NULL, timestamp TEXT NOT NULL,
                    FOREIGN KEY(run_id,record_id) REFERENCES records(run_id,record_id));
                CREATE TABLE IF NOT EXISTS discovery_validation_runs (
                    validation_id INTEGER PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(run_id),
                    records_hash TEXT NOT NULL, policy_version TEXT NOT NULL, timestamp TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS discovery_quarantine_items (
                    item_id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(run_id),
                    agent_id TEXT NOT NULL, item_kind TEXT NOT NULL, payload TEXT NOT NULL,
                    reason TEXT NOT NULL, policy_version TEXT NOT NULL, timestamp TEXT NOT NULL);
                CREATE TRIGGER IF NOT EXISTS dispositions_no_update BEFORE UPDATE ON discovery_dispositions
                    BEGIN SELECT RAISE(ABORT,'Discovery history is append-only'); END;
                CREATE TRIGGER IF NOT EXISTS dispositions_no_delete BEFORE DELETE ON discovery_dispositions
                    BEGIN SELECT RAISE(ABORT,'Discovery history is append-only'); END;
            ''')
            for table in ('discovery_quarantine_items','discovery_validation_runs'):
                for operation in ('UPDATE','DELETE'):
                    db.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_no_{operation.lower()} BEFORE {operation} ON {table} BEGIN SELECT RAISE(ABORT,'Discovery history is append-only'); END")

    def records(self, run_id):
        with connect(self.repo.path) as db:
            rows = db.execute('SELECT record_id,payload FROM records WHERE run_id=? ORDER BY rowid', (run_id,)).fetchall()
        return {key: json.loads(payload) for key, payload in rows}

    def verify_snapshot(self, run_id):
        with connect(self.repo.path) as db:
            row = db.execute('SELECT payload FROM snapshots JOIN runs USING(snapshot_id) WHERE run_id=?', (run_id,)).fetchone()
        if not row or json.loads(row[0]) != Sources(self.root).inventory():
            raise InvalidDiscovery('Source snapshot changed; discovery must be revalidated')
        self.snapshot_files = {item['path']:item['fingerprint'] for item in json.loads(row[0])}

    def quarantine_item(self, run_id, agent_id, kind, item, reason):
        item_id = stable_id('quarantine',run_id,agent_id,kind,item,reason,VERSION)
        with connect(self.repo.path) as db:
            db.execute('INSERT OR IGNORE INTO discovery_quarantine_items VALUES (?,?,?,?,?,?,?,?)',
                (item_id,run_id,agent_id,kind,json.dumps(item,ensure_ascii=False,sort_keys=True),reason,VERSION,now()))

    @staticmethod
    def records_hash(records):
        return stable_id('validation', records)

    def decision(self, run_id, record_id, state, reason, details=None):
        record = self.repo.get(run_id, record_id)
        digest = stable_id('record', record.model_dump(mode='json'))
        encoded = json.dumps(details or {}, sort_keys=True, ensure_ascii=False)
        with connect(self.repo.path) as db:
            last = db.execute('SELECT state,reason,details,subject_hash,policy_version FROM discovery_dispositions WHERE run_id=? AND record_id=? ORDER BY event_id DESC LIMIT 1',
                              (run_id, record_id)).fetchone()
            if last == (state, reason, encoded, digest, VERSION):
                return
            db.execute('INSERT INTO discovery_dispositions(run_id,record_id,state,reason,details,subject_hash,policy_version,timestamp) VALUES (?,?,?,?,?,?,?,?)',
                       (run_id, record_id, state, reason, encoded, digest, VERSION, now()))

    def states(self, run_id):
        with connect(self.repo.path) as db:
            rows = db.execute('''SELECT record_id,state,reason,details,subject_hash,policy_version,event_id FROM discovery_dispositions
                WHERE event_id IN (SELECT max(event_id) FROM discovery_dispositions WHERE run_id=? GROUP BY record_id)''', (run_id,)).fetchall()
        return {r[0]: dict(state=r[1], reason=r[2], details=json.loads(r[3]), subject_hash=r[4], policy_version=r[5],event_id=r[6]) for r in rows}

    def latest_result(self, run_id, agent):
        with connect(self.repo.path) as db:
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            row = None
            if 'agent_result_revisions' in tables:
                row = db.execute('SELECT payload FROM agent_result_revisions WHERE run_id=? AND agent_id=? ORDER BY revision DESC LIMIT 1', (run_id, agent)).fetchone()
            if row is None and 'agent_results' in tables:
                row = db.execute('SELECT payload FROM agent_results WHERE run_id=? AND agent_id=?', (run_id, agent)).fetchone()
        return json.loads(row[0]) if row else dict(findings=[], fields=[], associations=[], limitations=[])

    @staticmethod
    def field_from_definition(record):
        payload = json.loads(record.definition)
        return SimpleNamespace(raw_value=payload.get('agent_reported_value', payload['raw_value']),
            raw_values=payload.get('raw_values', []), value_type=payload['value_type'],
            source_quote=payload['source_quote'], uncertainty=payload.get('uncertainty', 'unknown'))

    def proof(self, record, records):
        for reference in record.evidence_ids:
            e = records.get(reference)
            if not e or 'observed_content' not in e:
                raise InvalidDiscovery('Missing same-run source evidence')
            asset = records.get(e['asset_id'])
            if not asset or e['fingerprint'] != asset['fingerprint'] or e['locator']['path'] != asset['source_location']:
                raise InvalidDiscovery('Evidence fingerprint or locator mismatch')
            if e['fingerprint'] != self.snapshot_files.get(e['locator']['path']):
                raise InvalidDiscovery('Evidence does not belong to registered source snapshot')
        if isinstance(record, RelationshipCandidate):
            return validate_relationship(record, records)
        if isinstance(record, SemanticCandidate):
            if len(record.evidence_ids) != 1:
                raise InvalidDiscovery('Document attribute must have one page provenance')
            e = EvidenceRecord.model_validate(records[record.evidence_ids[0]])
            if record.source_references != [e.asset_id]:
                raise InvalidDiscovery('Semantic source reference differs from page asset')
            result = validated_field(self.field_from_definition(record), e)
            saved = json.loads(record.definition)
            if saved.get('validation_policy') != VERSION or any(saved.get(key) != result[key] for key in result):
                raise InvalidDiscovery('Attribute needs a traceable validated transformation revision')
            return result
        raise InvalidDiscovery('Not a discovery candidate')

    def reconcile(self, run_id):
        self.verify_snapshot(run_id)
        records = self.records(run_id)
        prior = self.states(run_id)
        for key, payload in records.items():
            if not key.startswith(('RelationshipCandidate:', 'SemanticCandidate:')):
                continue
            if prior.get(key, {}).get('state') == 'superseded':
                continue
            model = RelationshipCandidate if key.startswith('RelationshipCandidate:') else SemanticCandidate
            record = model.model_validate(payload)
            if isinstance(record,SemanticCandidate) and record.candidate_type!='document_extracted_attribute':
                continue  # A05 plan proposals use their own immutable validation/review boundary.
            if isinstance(record,RelationshipCandidate) and record.discovery_method=='A05_declarative_plan':
                continue
            try:
                if record.status != 'proposed':
                    raise InvalidDiscovery('Rejected proposal')
                proof = self.proof(record, records)
            except ValueError as exc:
                self.decision(run_id, key, 'quarantined', str(exc))
            else:
                self.decision(run_id, key, 'eligible', 'Validation passed; human review still required', proof)
        states = self.states(run_id)
        covered = {records[k]['evidence_ids'][0] for k, d in states.items()
                   if d['state'] == 'eligible' and k.startswith('SemanticCandidate:')}
        aliases = {}
        with connect(self.repo.path) as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='evidence_aliases'").fetchone():
                aliases = {(a, tag): eid for a, tag, eid in db.execute('SELECT agent_id,alias,evidence_id FROM evidence_aliases WHERE run_id=?', (run_id,))}
        current_statements = set()
        for agent in ('A02', 'A03', 'A04'):
            for item in self.latest_result(run_id, agent)['findings']:
                eid = aliases.get((agent, item['evidence']))
                try:
                    finding = SimpleNamespace(**dict(evidence_pointer=None, **item)) if 'evidence_pointer' not in item else SimpleNamespace(**item)
                    validate_finding(finding, EvidenceRecord.model_validate(records[eid]))
                except (ValueError, KeyError):
                    continue
                current_statements.add(item['statement'] + ' Uncertainty: ' + item['uncertainty'])
        quarantine_descriptions = {r['description'] for r in records.values() if r.get('exception_type') == 'invalid_inference_quarantined'}
        canonical_exceptions = {}
        def issue_identity(record):
            return stable_id('issue',record['exception_type'],record['description'],
                sorted(record['affected_references']),sorted(record['evidence_ids']))
        for key, record in records.items():
            if key.startswith('KnowledgeException:'):
                canonical_exceptions[issue_identity(record)] = key
        for key, record in records.items():
            if not key.startswith('KnowledgeException:'):
                continue
            kind = record['exception_type']
            state, reason = 'open', 'Unresolved uncertainty retained for review'
            details = {'classification':'review_context_only'}
            canonical = canonical_exceptions[issue_identity(record)]
            if canonical != key:
                state, reason = 'superseded', 'Duplicate exception; canonical issue retained separately'
                details['replacement_id'] = canonical
            elif kind == 'coverage' and record['description'] == 'No structured field extraction returned for this page' and set(record['evidence_ids']) <= covered:
                state, reason = 'resolved', 'Later validated field revisions cover the cited page'
            elif kind == 'invalid_inference_quarantined':
                state, reason = 'rejected', 'Invalid inference retained as audit history, not a current issue'
            elif kind == 'discovery_limitation' and record['description'] in quarantine_descriptions:
                state, reason = 'superseded', 'Duplicate rejection notice; see original quarantine history'
            elif kind == 'operational_interpretation_requires_validation' and record['description'] not in current_statements:
                state, reason = 'rejected', 'Interpretation is excluded by current citation validation'
            elif kind == 'execution_failure' and any(d['state'] == 'eligible' for d in states.values()):
                state, reason = 'resolved', 'Later validation produced eligible discoveries; failed attempt remains recorded'
            self.decision(run_id, key, state, reason, details)
        digest = self.records_hash(records)
        with connect(self.repo.path) as db:
            latest = db.execute('SELECT records_hash,policy_version FROM discovery_validation_runs WHERE run_id=? ORDER BY validation_id DESC LIMIT 1', (run_id,)).fetchone()
            if latest != (digest, VERSION):
                db.execute('INSERT INTO discovery_validation_runs(run_id,records_hash,policy_version,timestamp) VALUES (?,?,?,?)', (run_id, digest, VERSION, now()))
        return self.eligible_discovery(run_id)

    def eligible_discovery(self, run_id):
        """Fail-closed input boundary for later integration; does not execute Stage 3."""
        self.verify_snapshot(run_id)
        records = self.records(run_id)
        with connect(self.repo.path) as db:
            manifest = db.execute('SELECT records_hash,policy_version FROM discovery_validation_runs WHERE run_id=? ORDER BY validation_id DESC LIMIT 1', (run_id,)).fetchone()
        if manifest != (self.records_hash(records), VERSION):
            raise InvalidDiscovery('Missing or stale validation manifest')
        states = self.states(run_id)
        eligible, conflicts, issues, history = [], [], [], []
        for key, payload in records.items():
            disposition = states.get(key)
            if not disposition:
                continue
            entry = dict(record_id=key, effective_state=disposition['state'], disposition=disposition, record=payload)
            if key.startswith('KnowledgeException:'):
                entry['effective_record'] = dict(payload,resolution_status=disposition['state'])
            if disposition['state'] == 'eligible':
                model = RelationshipCandidate if key.startswith('RelationshipCandidate:') else SemanticCandidate
                record = model.model_validate(payload)
                if disposition['subject_hash'] != stable_id('record', record.model_dump(mode='json')) or disposition['policy_version'] != VERSION:
                    raise InvalidDiscovery('Candidate validation is stale')
                self.proof(record, records)
                eligible.append(entry)
            elif disposition['state'] == 'quarantined':
                conflicts.append(entry)
            elif disposition['state'] == 'open':
                issues.append(entry)
            else:
                history.append(entry)
        measured = [dict(evidence_id=k, classification='measured_observation', locator=r['locator'],
            measurement=r['observed_content']) for k, r in records.items() if r.get('evidence_type') in ('schema', 'profile', 'overlap', 'event_profile')]
        return dict(run_id=run_id, validation_policy=VERSION, approved=False,
            eligible_candidates=eligible, unresolved_conflicts=conflicts, open_issues=issues,
            historical_records=history, measured_observations=measured,
            counts=dict(eligible=len(eligible), quarantined=len(conflicts), open=len(issues),
                        lifecycle=dict(Counter(d['state'] for d in states.values()))))

    def remediate(self, run_id):
        """Replay stored extraction outputs offline; originals are never rewritten."""
        self.verify_snapshot(run_id)
        records = self.records(run_id)
        aliases = {}
        fields = []
        with connect(self.repo.path) as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='evidence_aliases'").fetchone():
                aliases = {(agent,tag): eid for agent,tag,eid in db.execute('SELECT agent_id,alias,evidence_id FROM evidence_aliases WHERE run_id=?', (run_id,))}
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='api_requests'").fetchone():
                responses = db.execute("SELECT agent_id,response FROM api_requests WHERE run_id=? AND state='completed' ORDER BY rowid", (run_id,)).fetchall()
            else:
                responses = []
        for agent,response in responses:
            for call in json.loads(response).get('tool_calls', []):
                if call['name'] == 'DiscoveryResult':
                    for item in call['args'].get('findings',[]):
                        try:
                            eid=aliases[(agent,item['evidence'])]
                            finding=SimpleNamespace(**dict(evidence_pointer=None, **item)) if 'evidence_pointer' not in item else SimpleNamespace(**item)
                            validate_finding(finding,EvidenceRecord.model_validate(records[eid]))
                        except (ValueError,KeyError) as exc:
                            self.quarantine_item(run_id,agent,'finding',item,str(exc))
                    for item in call['args'].get('fields', []):
                        if agent=='A03': fields.append(item)
                        else: self.quarantine_item(run_id,agent,'field',item,'Field output outside agent contract')
        # Include legacy persisted candidates even if there is no saved model response.
        proposals = []
        for key, payload in records.items():
            if key.startswith('SemanticCandidate:'):
                old = SemanticCandidate.model_validate(payload)
                if json.loads(old.definition).get('validation_policy') == VERSION:
                    continue
                proposals.append((old, self.field_from_definition(old), old.evidence_ids[0]))
        for item in fields:
            eid = aliases.get(('A03',item.get('evidence')))
            if eid:
                proposals.append((None, SimpleNamespace(**dict(raw_values=[], **item)) if 'raw_values' not in item else SimpleNamespace(**item), eid))
        for old, field, eid in proposals:
            try:
                proof = validated_field(field, EvidenceRecord.model_validate(records[eid]))
            except (ValueError, KeyError) as exc:
                if not old:
                    self.quarantine_item(run_id,'A03','field',vars(field),str(exc))
                continue
            name = old.proposed_business_name if old else field.proposed_name
            # Identity is based on the validated source spans, not a model's formatting.
            identity = dict(name=name, evidence=eid, transforms=proof['transformations'], value_type=proof['value_type'])
            new_id = stable_id('SemanticCandidate', VERSION, identity)
            definition = dict(proof, validation_policy=VERSION)
            # Do not let alternative agent formatting change an existing revision.
            try:
                existing = self.repo.get(run_id, new_id)
            except KeyError:
                e = records[eid]
                existing = SemanticCandidate(run_id=run_id, version=2, candidate_id=new_id,
                    candidate_type='document_extracted_attribute', proposed_business_name=name,
                    definition=json.dumps(definition, ensure_ascii=False, separators=(',', ':')),
                    source_references=[e['asset_id']], evidence_ids=[eid],
                    confidence_rationale='Unapproved interpretation; exact source spans and allowlisted deterministic transforms validated')
                self.repo.put(existing)
            if old:
                self.decision(run_id, old.candidate_id, 'superseded', 'Replaced by traceable transformation revision', {'replacement_id': new_id})
        return self.reconcile(run_id)
