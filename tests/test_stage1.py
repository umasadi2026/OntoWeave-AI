import hashlib
import socket
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from contextlib import closing
from pydantic import ValidationError
from ontoweave.contracts import (SourceAsset, EvidenceRecord, AttributeMetadata,
    RelationshipCandidate, SemanticCandidate, KnowledgeException, Locator)
from ontoweave.repository import Repository, REGISTRIES
from ontoweave.sources import Sources, fingerprint, stable_id, bounded
from ontoweave.stage1 import initialize

ROOT = Path(__file__).resolve().parents[1]
ZIP = ROOT / 'Project_Documentation/Data_Foundation/SemantiQ_Weave_Pilot_v1.0_Runtime_Sources.zip'


class Stage1Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        with zipfile.ZipFile(ZIP) as archive:
            for entry in archive.infolist():
                if entry.filename.startswith('data/sources/'):
                    target = self.root / entry.filename
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(archive.read(entry))
        self.sources = Sources(self.root)

    def test_archive_bytes_and_inventory(self):
        with zipfile.ZipFile(ZIP) as archive:
            entries = [e for e in archive.infolist() if e.filename.startswith('data/sources/')]
            self.assertEqual(len(entries), 14)
            for entry in entries:
                self.assertEqual((ROOT / entry.filename).read_bytes(), archive.read(entry))
        self.assertEqual(len(self.sources.inventory()), 14)

    def test_sqlite_schema_sample_and_write_denial(self):
        before = fingerprint(self.sources.paths['S01'])
        for table in self.sources.tables():
            self.assertTrue(self.sources.schema(table)['columns'])
            self.assertLessEqual(len(self.sources.sample_table(table, 2)), 2)
        with self.sources.sqlite() as db:
            with self.assertRaises(sqlite3.OperationalError):
                db.execute('CREATE TABLE forbidden_test(x)')
        self.assertEqual(before, fingerprint(self.sources.paths['S01']))

    def test_query_injection_and_limits(self):
        for name in ['sqlite_master', 'x; DROP TABLE x', '" OR 1=1 --']:
            with self.assertRaises(ValueError):
                self.sources.sample_table(name)
        for limit in [0, 101, -1, True, '5']:
            with self.assertRaises(ValueError):
                self.sources.sample_csv('billing.csv', limit)

    def test_path_restrictions(self):
        for name in ['../billing.csv', '..\\billing.csv', str(ROOT / '.env'), 'C:secret.csv']:
            with self.assertRaises((ValueError, FileNotFoundError)):
                self.sources.file('S02', name)
        with self.assertRaises(ValueError):
            self.sources.file('S03', 'billing.csv')

    def test_csv_physical_rows_and_pdf_assets(self):
        sample = self.sources.sample_csv('billing.csv', 2)
        self.assertEqual([r['physical_row'] for r in sample['rows']], [2, 3])
        for item in self.sources.inventory():
            if item['source_id'] == 'S03':
                self.assertEqual(self.sources.pdf_asset(Path(item['path']).name)['fingerprint'], item['fingerprint'])

    def test_multiline_csv_locator(self):
        path = self.sources.paths['S02'] / 'test.csv'
        path.write_text('id,text\n1,"first\nsecond"\n2,last\n', encoding='utf-8')
        rows = self.sources.sample_csv('test.csv')['rows']
        self.assertEqual([r['physical_row'] for r in rows], [2, 4])

    def test_offline_init_empty_registries_and_restart(self):
        with patch.object(socket, 'socket', side_effect=AssertionError('Network forbidden')):
            first = initialize(self.root)
            second = initialize(self.root)
        self.assertEqual(first['snapshot_id'], second['snapshot_id'])
        self.assertNotEqual(first['run_id'], second['run_id'])
        with closing(sqlite3.connect(self.root / 'runtime/registries.sqlite3')) as db:
            for table in REGISTRIES:
                self.assertEqual(db.execute(f'SELECT count(*) FROM {table}').fetchone()[0], 0)
        with closing(sqlite3.connect(self.root / 'runtime/metadata.sqlite3')) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM source_registry').fetchone()[0], 3)
            self.assertEqual(db.execute('SELECT count(*) FROM records').fetchone()[0], 28)
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])

    def records(self):
        info = initialize(self.root)
        repo = Repository(self.root / 'runtime/metadata.sqlite3')
        item = self.sources.inventory()[0]
        asset_id = stable_id('SourceAsset', item['source_id'], item['path'], item['fingerprint'])
        evidence = EvidenceRecord(run_id=info['run_id'], evidence_id='EvidenceRecord:test', agent_id='A02',
            source_id=item['source_id'], asset_id=asset_id, evidence_type='file_inventory',
            locator=Locator(kind='file', path=item['path']), observed_content={'bytes':item['bytes']},
            extraction_method='stat', fingerprint=item['fingerprint'])
        return repo, evidence

    def test_all_contract_types_roundtrip(self):
        repo, evidence = self.records()
        repo.put(evidence)
        common = dict(run_id=evidence.run_id, evidence_ids=[evidence.evidence_id])
        records = [
            AttributeMetadata(**common, attribute_id='AttributeMetadata:test', asset_id=evidence.asset_id, original_field_name='test'),
            RelationshipCandidate(**common, relationship_id='RelationshipCandidate:test', from_reference=evidence.asset_id,
                to_reference=evidence.asset_id, relationship_type='test', discovery_method='test', confidence_rationale='test only'),
            SemanticCandidate(**common, candidate_id='SemanticCandidate:test', candidate_type='test', proposed_business_name='test',
                definition='test only', source_references=[evidence.asset_id], confidence_rationale='test only'),
            KnowledgeException(**common, exception_id='KnowledgeException:test', exception_type='test', description='test only',
                affected_references=[evidence.asset_id], recommended_action='review')]
        for record in [evidence] + records:
            repo.put(record)
            key = next(k for k in type(record).model_fields if k.endswith('_id') and k not in ('run_id', 'asset_id', 'source_id', 'agent_id'))
            self.assertEqual(repo.get(record.run_id, getattr(record, key)), record)

    def test_missing_evidence_immutable_and_fingerprint(self):
        repo, evidence = self.records()
        with self.assertRaises(ValueError):
            repo.put(evidence.model_copy(update={'asset_id':'SourceAsset:missing'}))
        with self.assertRaises(ValueError):
            repo.put(evidence.model_copy(update={'fingerprint':'wrong'}))
        repo.put(evidence)
        with self.assertRaises(ValueError):
            repo.put(evidence.model_copy(update={'observed_content':'changed'}))
        with self.assertRaises(ValueError):
            repo.put(AttributeMetadata(run_id=evidence.run_id, attribute_id='AttributeMetadata:bad',
                asset_id=evidence.asset_id, original_field_name='test', evidence_ids=['EvidenceRecord:missing']))

    def test_locator_and_model_validation(self):
        for args in [dict(kind='pdf_page', path='data/x.pdf'), dict(kind='csv_row', path='data/x.csv'),
                     dict(kind='file', path='../.env'), dict(kind='sqlite_record', path='data/x.db', table='x')]:
            with self.assertRaises(ValidationError):
                Locator(**args)
        with self.assertRaises(ValidationError):
            AttributeMetadata(run_id='r', attribute_id='a', asset_id='s', original_field_name='x', evidence_ids=[])

    def test_source_change_changes_snapshot(self):
        first = initialize(self.root)
        with (self.sources.paths['S02'] / 'billing.csv').open('a', encoding='utf-8') as handle:
            handle.write('\n')
        self.assertNotEqual(first['snapshot_id'], initialize(self.root)['snapshot_id'])

    def test_result_byte_budget(self):
        with self.assertRaises(ValueError):
            bounded({'oversize': 'x' * 65536})

    def test_sqlite_work_budget(self):
        with self.sources.sqlite() as db:
            with self.assertRaises(sqlite3.OperationalError):
                db.execute('WITH RECURSIVE n(x) AS (VALUES(1) UNION ALL SELECT x+1 FROM n WHERE x<10000000) SELECT sum(x) FROM n').fetchone()


if __name__ == '__main__':
    unittest.main()
