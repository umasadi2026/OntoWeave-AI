"""Generic synthetic fixtures, offline only; no private expected answers."""
import json
import socket
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from ontoweave.contracts import RelationshipCandidate, SemanticCandidate, KnowledgeException, EvidenceRecord
from ontoweave.discovery_agents import DiscoveryAgent, DiscoveryResult, Finding, ExtractedField
from ontoweave.discovery_governance import DiscoveryGovernance
from ontoweave.discovery_validation import (InvalidDiscovery, validated_field, validate_finding,
    validate_relationship, VERSION)
from ontoweave.repository import connect, REGISTRIES
from ontoweave.sources import fingerprint, stable_id
from ontoweave.stage1 import initialize


class RemediationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        db = self.root/'data/sources/S01_clinical/clinical_system.db'
        db.parent.mkdir(parents=True)
        with connect(db) as con:
            con.executescript("CREATE TABLE parent(k TEXT PRIMARY KEY); INSERT INTO parent VALUES ('X'),('Y'); CREATE TABLE child(k TEXT, seq INTEGER); INSERT INTO child VALUES ('X',1),('X',2),('Y',1);")
        csv = self.root/'data/sources/S02_revenue_cycle'
        csv.mkdir(parents=True)
        (csv/'example.csv').write_text('ref,value\nZ,10\n',encoding='utf-8')
        pdf = self.root/'data/sources/S03_documents'
        pdf.mkdir(parents=True)
        (pdf/'example.pdf').write_bytes(b'offline test asset; no PDF extraction in these tests')
        (self.root/'config').mkdir()
        (self.root/'config/runtime_business_context.md').write_text('Neutral test context',encoding='utf-8')
        self.info = initialize(self.root)
        self.run = self.info['run_id']
        self.agent = DiscoveryAgent(self.root,self.run,'A02')
        self.agent.prepare()
        self.gov = DiscoveryGovernance(self.root)

    def document(self,text):
        store = DiscoveryAgent(self.root,self.run,'A03').store
        path = self.root/'data/sources/S03_documents/example.pdf'
        asset = store.asset('S03/example.pdf','S03',path.relative_to(self.root).as_posix(),fingerprint(path),'pdf')
        tag = store.observe('page:1',asset,dict(kind='pdf_page',path=asset.source_location,page=1),{'text':text,'page_count':1},'test_text')
        return store, tag, store.evidence[tag]

    def field(self,quote,raw,kind='text',values=None):
        return ExtractedField(evidence='e1',proposed_name='proposed',source_quote=quote,raw_value=raw,
                              value_type=kind,uncertainty='unapproved',raw_values=values or [])

    def test_currency_source_and_transform_are_traceable(self):
        text = 'Reported amount: $1,234.50'
        _,_,e = self.document(text)
        proof = validated_field(self.field(text,'1234.50','decimal'),e)
        self.assertEqual(proof['raw_value'],'$1,234.50')
        self.assertEqual(proof['normalized_value'],'1234.50')
        t = proof['transformations'][0]
        self.assertEqual(text[t['start']:t['end']],t['source_value'])
        with self.assertRaises(InvalidDiscovery): validated_field(self.field(text,'999.00','decimal'),e)
        with self.assertRaises(InvalidDiscovery): validated_field(self.field(text,'1,23.50','decimal'),e)

    def test_valid_multi_values_and_missing_member(self):
        text = 'CODE-A | first item\n CODE-B | second item'
        _,_,e = self.document(text)
        proof = validated_field(self.field(text,'CODE-A, CODE-B'),e)
        self.assertEqual(proof['raw_value'],['CODE-A','CODE-B'])
        self.assertEqual(proof['normalized_value'],['CODE-A','CODE-B'])
        with self.assertRaises(InvalidDiscovery): validated_field(self.field(text,'CODE-A, invented'),e)
        with self.assertRaises(InvalidDiscovery): validated_field(self.field(text,'CODE'),e)

    def test_dates_unknowns_and_ambiguity(self):
        text = 'Date: Jan 05, 2024; status: not known'
        _,_,e = self.document(text)
        proof = validated_field(self.field(text,'2024-01-05','date'),e)
        self.assertEqual(proof['raw_value'],'Jan 05, 2024')
        self.assertEqual(proof['normalized_value'],'2024-01-05')
        self.assertIsNone(validated_field(self.field(text,'not known','unknown'),e)['normalized_value'])
        with self.assertRaises(InvalidDiscovery): validated_field(self.field(text,'0','decimal'),e)
        _,_,ambiguous = self.document('Amount $10.00 and fee $10.00')
        with self.assertRaises(InvalidDiscovery): validated_field(self.field(ambiguous.observed_content['text'],'10.00','decimal'),ambiguous)

    def test_pointer_citations_do_not_turn_paraphrases_into_quotes(self):
        tag = next(t for t,e in self.agent.store.evidence.items() if e.evidence_type=='schema')
        e = self.agent.store.evidence[tag]
        finding = Finding(statement='Proposed interpretation of observed schema',evidence=tag,source_quote=None,evidence_pointer='/row_count',uncertainty='requires review')
        self.assertEqual(validate_finding(finding,e)['classification'],'agent_interpretation')
        bad = finding.model_copy(update={'source_quote':'invented quotation'})
        with self.assertRaises(InvalidDiscovery): validate_finding(bad,e)
        with self.assertRaises(InvalidDiscovery): validate_finding(finding.model_copy(update={'evidence_pointer':'/missing'}),e)
        with self.assertRaises(InvalidDiscovery): validate_finding(finding.model_copy(update={'evidence_pointer':'/columns/-1'}),e)
        schema = self.agent.final_schema()
        schema.model_validate(dict(findings=[finding.model_dump()],fields=[],associations=[],limitations=[]))

    def relationship(self,label='association',cardinality='unknown',reverse=False):
        result = self.agent.structured.overlap('S01/parent','k','S01/child','k')
        a,b = self.agent.store.refs['S01/parent'], self.agent.store.refs['S01/child']
        if reverse: a,b=b,a
        return RelationshipCandidate(run_id=self.run,relationship_id=stable_id('RelationshipCandidate',label,cardinality,reverse),
            from_reference=a,to_reference=b,relationship_type=label,cardinality=cardinality,
            discovery_method='test',evidence_ids=[self.agent.store.evidence[result['evidence']].evidence_id],confidence_rationale='unapproved')

    def test_cardinality_contradiction_rejected_and_reverse_checked(self):
        records = self.gov.records(self.run)
        correct = self.relationship()
        records = self.gov.records(self.run)
        self.assertEqual(validate_relationship(correct,records)['measured_cardinality'],'one-to-many')
        wrong = self.relationship('association (1-to-1)')
        with self.assertRaises(InvalidDiscovery): validate_relationship(wrong,records)
        with self.assertRaises(InvalidDiscovery): validate_relationship(self.relationship(cardinality='many-to-one'),records)
        reverse = self.relationship(cardinality='many-to-one',reverse=True)
        self.assertEqual(validate_relationship(reverse,records)['measured_cardinality'],'many-to-one')

    def test_gate_quarantines_contradiction_and_is_idempotent(self):
        wrong = self.relationship('association (1-to-1)')
        self.gov.repo.put(wrong)
        with self.assertRaises(InvalidDiscovery): self.gov.eligible_discovery(self.run)
        bundle = self.gov.reconcile(self.run)
        self.assertIn(wrong.relationship_id,[e['record_id'] for e in bundle['unresolved_conflicts']])
        self.assertNotIn(wrong.relationship_id,[e['record_id'] for e in bundle['eligible_candidates']])
        with connect(self.gov.repo.path) as db: before=db.execute('SELECT count(*) FROM discovery_dispositions').fetchone()[0]
        self.gov.reconcile(self.run)
        with connect(self.gov.repo.path) as db:
            self.assertEqual(before,db.execute('SELECT count(*) FROM discovery_dispositions').fetchone()[0])
            with self.assertRaises(Exception): db.execute("UPDATE discovery_dispositions SET state='eligible'")

    def test_new_record_and_changed_source_fail_closed(self):
        self.gov.reconcile(self.run)
        record = self.relationship('new association')
        self.gov.repo.put(record)
        with self.assertRaises(InvalidDiscovery): self.gov.eligible_discovery(self.run)
        self.gov.reconcile(self.run)
        with (self.root/'data/sources/S02_revenue_cycle/example.csv').open('a') as handle: handle.write('\n')
        with self.assertRaises(InvalidDiscovery): self.gov.eligible_discovery(self.run)

    def test_measurement_tampering_and_duplicate_observations(self):
        record = self.relationship()
        records = self.gov.records(self.run)
        evidence_id = record.evidence_ids[0]
        records[evidence_id] = json.loads(json.dumps(records[evidence_id]))
        records[evidence_id]['observed_content']['left_unique']=False
        with self.assertRaises(InvalidDiscovery): validate_relationship(record,records)
        records = self.gov.records(self.run)
        row = next(r for r in records.values() if r.get('evidence_type')=='record')
        records['duplicate'] = row
        self.assertEqual(validate_relationship(record,records)['measured_cardinality'],'one-to-many')

    def test_remediation_preserves_raw_records_and_resolves_coverage(self):
        store,tag,e = self.document('Reported amount: $1,234.50')
        old = SemanticCandidate(run_id=self.run,candidate_id='SemanticCandidate:legacy',candidate_type='document_extracted_attribute',
            proposed_business_name='Proposed amount',definition=json.dumps(dict(raw_value='1234.50',value_type='decimal',source_quote=e.observed_content['text'],uncertainty='review')),
            source_references=[e.asset_id],evidence_ids=[e.evidence_id],confidence_rationale='unapproved')
        self.gov.repo.put(old)
        store.exception('No structured field extraction returned for this page',[e.asset_id],[tag])
        store.exception('Test unresolved meaning',[e.asset_id],[tag],'discovery_limitation')
        duplicate = KnowledgeException(run_id=self.run,exception_id='KnowledgeException:duplicate',
            exception_type='discovery_limitation',description='Test unresolved meaning',affected_references=[e.asset_id],
            evidence_ids=[e.evidence_id],recommended_action='Human review')
        self.gov.repo.put(duplicate)
        store.exception('Test rejected output',[e.asset_id],[tag],'invalid_inference_quarantined')
        before=self.gov.records(self.run)
        with patch.object(socket,'socket',side_effect=AssertionError('No network')):
            bundle=self.gov.remediate(self.run)
        after=self.gov.records(self.run)
        for key,value in before.items(): self.assertEqual(after[key],value)
        states=self.gov.states(self.run)
        self.assertEqual(states[old.candidate_id]['state'],'superseded')
        self.assertTrue(any(d['state']=='resolved' for d in states.values()))
        self.assertTrue(any(d['state']=='rejected' for d in states.values()))
        self.assertTrue(bundle['open_issues'])
        self.assertEqual(sum(issue['record']['description']=='Test unresolved meaning' for issue in bundle['open_issues']),1)
        resolved=[h for h in bundle['historical_records'] if h['effective_state']=='resolved']
        self.assertTrue(all(h['effective_record']['resolution_status']=='resolved' for h in resolved))
        self.assertTrue(any(e['record_id'].startswith('SemanticCandidate:') for e in bundle['eligible_candidates']))
        count=len(after)
        self.gov.remediate(self.run)
        self.assertEqual(len(self.gov.records(self.run)),count)
        with connect(self.root/'runtime/registries.sqlite3') as db:
            for table in REGISTRIES: self.assertEqual(db.execute(f'SELECT count(*) FROM {table}').fetchone()[0],0)

    def test_forged_normalized_zero_is_not_eligible(self):
        _,_,e = self.document('Amount: unknown')
        field=self.field(e.observed_content['text'],'unknown','unknown')
        proof=validated_field(field,e)
        proof['normalized_value']='0.00'
        record=SemanticCandidate(run_id=self.run,candidate_id='SemanticCandidate:forged',candidate_type='document_extracted_attribute',
            proposed_business_name='Proposed amount',definition=json.dumps(dict(proof,validation_policy=VERSION)),
            source_references=[e.asset_id],evidence_ids=[e.evidence_id],confidence_rationale='test only')
        self.gov.repo.put(record)
        bundle=self.gov.reconcile(self.run)
        self.assertIn(record.candidate_id,[c['record_id'] for c in bundle['unresolved_conflicts']])
        self.assertNotIn(record.candidate_id,[c['record_id'] for c in bundle['eligible_candidates']])


if __name__ == '__main__': unittest.main()
