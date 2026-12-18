"""Offline only: fakes exercise paid-call boundaries without a network client."""
import json
import socket
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from langchain_core.messages import AIMessage, HumanMessage
from ontoweave.stage1 import initialize
from ontoweave.sources import Sources
from ontoweave.repository import connect, REGISTRIES
from ontoweave.discovery_agents import DiscoveryAgent, DiscoveryResult, normalize
from ontoweave.discovery_tools import profile, extract_pdfs
from ontoweave.llm_budget import Budget, BudgetStop

ROOT=Path(__file__).resolve().parents[1]


class OfflineModel:
    def __init__(self, response=None, failure=False):
        self.calls=0
        self.response=response
        self.failure=failure

    def invoke(self,*args,**kwargs):
        self.calls+=1
        if self.failure: raise RuntimeError('DO NOT LOG simulated credential')
        return self.response or AIMessage(content='test',usage_metadata={'input_tokens':10,'output_tokens':5,'total_tokens':15})


class Stage2Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        with zipfile.ZipFile(ROOT/'Project_Documentation/Data_Foundation/SemantiQ_Weave_Pilot_v1.0_Runtime_Sources.zip') as archive:
            for entry in archive.infolist():
                if entry.filename.startswith('data/sources/'):
                    path=self.root/entry.filename
                    path.parent.mkdir(parents=True,exist_ok=True)
                    path.write_bytes(archive.read(entry))
        (self.root/'config').mkdir()
        (self.root/'config/runtime_business_context.md').write_text('General fictional revenue cycle context',encoding='utf-8')
        self.info=initialize(self.root)

    def agent(self, agent_id='A02'):
        return DiscoveryAgent(self.root,self.info['run_id'],agent_id)

    def test_deterministic_profiles_preserve_unknown_decimal(self):
        p=profile(['1.10','2.20','',None])
        self.assertEqual(p['total'],'3.30')
        self.assertEqual(p['null_or_empty'],2)
        self.assertFalse(p['candidate_key'])
        self.assertEqual(normalize('Not established','unknown'),None)
        self.assertEqual(normalize('$1,000.20','decimal'),'1000.20')
        self.assertEqual(normalize('Nov 02, 2026','date'),'2026-11-02')

    def test_a02_actual_tools_profiles_and_relationships(self):
        agent=self.agent()
        with patch.object(socket,'socket',side_effect=AssertionError('Offline only')):
            context=agent.prepare()
        self.assertTrue(agent.structured.datasets)
        counts=agent.store.counts()
        self.assertGreater(counts['AttributeMetadata'],0)
        self.assertGreater(counts['RelationshipCandidate'],0)
        first=next(iter(agent.structured.datasets))
        sample=agent.tools[0].invoke({'dataset':first,'limit':1})
        tag=json.loads(sample)[0]['evidence']
        self.assertIn(tag,agent.exposed)
        record=agent.store.evidence[tag]
        self.assertEqual(record.locator.kind,'sqlite_record')
        self.assertTrue(record.locator.record_key)
        with self.assertRaises((ValueError,KeyError)):
            agent.structured.overlap(first,'DROP TABLE',first,'fake')

    def test_schema_changes_are_discovered(self):
        path=self.root/'data/sources/S01_clinical/clinical_system.db'
        with connect(path) as db:
            db.execute('CREATE TABLE novel_source(unique_identifier TEXT PRIMARY KEY, amount TEXT)')
            db.execute("INSERT INTO novel_source VALUES ('unseen','2.34')")
        self.info=initialize(self.root)
        agent=self.agent()
        agent.prepare()
        self.assertIn('S01/novel_source',agent.structured.datasets)
        self.assertEqual(agent.structured.datasets['S01/novel_source']['profiles']['amount']['total'],'2.34')

    def test_pdf_page_evidence_and_extraction_quotes(self):
        agent=self.agent('A03'); agent.prepare()
        self.assertTrue(agent.pages)
        page=agent.pages[0]
        # Deliberately source-neutral field: exact first line, not a reference answer.
        quote=page['text'].splitlines()[0]
        result=DiscoveryResult(findings=[],fields=[dict(evidence=page['evidence'],proposed_name='document_heading',
            source_quote=quote,raw_value=quote,value_type='text',uncertainty='Proposed heading only')],associations=[],limitations=[])
        agent.persist_result(result)
        counts=agent.store.counts()
        self.assertEqual(counts['SemanticCandidate'],1)
        self.assertGreater(counts['KnowledgeException'],0)  # Other pages explicitly uncovered.
        evidence=agent.store.evidence[page['evidence']]
        self.assertEqual(evidence.locator.page,1)
        self.assertTrue(evidence.locator.path.endswith('.pdf'))

    def test_bad_citation_and_quote_rejected_before_candidates(self):
        agent=self.agent('A03'); agent.prepare()
        tag=agent.pages[0]['evidence']
        for evidence,quote in [('made_up','x'),(tag,'NONEXISTENT QUOTE XYZ')]:
            with self.assertRaises(ValueError):
                agent.persist_result(DiscoveryResult(findings=[dict(statement='test',evidence=evidence,source_quote=quote,
                    uncertainty='test')],fields=[],associations=[],limitations=[]))
        self.assertNotIn('SemanticCandidate',agent.store.counts())

    def test_pdf_failure_preserves_other_evidence_and_exception(self):
        (self.root/'data/sources/S03_documents/broken.pdf').write_bytes(b'not a pdf')
        self.info=initialize(self.root)
        agent=self.agent('A03'); agent.prepare()
        self.assertGreater(len(agent.pages),0)
        self.assertGreater(agent.store.counts()['KnowledgeException'],0)

    def test_a04_runtime_event_selection_and_group_locators(self):
        agent=self.agent('A04');agent.prepare()
        # Derive a test table/columns from observed data, without semantic mappings.
        key=next(k for k,d in agent.structured.datasets.items() if len(d['schema']['columns'])>=3 and k.startswith('S01/'))
        fields=list(agent.structured.datasets[key]['profiles'])
        result=agent.structured.operational(key,fields[0],fields[1],fields[2])
        self.assertEqual(sum(g['count'] for g in result['groups']),len(agent.structured.datasets[key]['rows']))
        self.assertTrue(result['groups'][0]['examples'][0]['locator']['record_key'])
        with self.assertRaises(ValueError):
            agent.structured.operational(key,'unknown',fields[1],fields[2])

    def test_registries_and_original_bytes_unchanged(self):
        before=Sources(self.root).inventory()
        for agent_id in ['A02','A03','A04']:
            info=initialize(self.root)
            DiscoveryAgent(self.root,info['run_id'],agent_id).prepare()
        self.assertEqual(before,Sources(self.root).inventory())
        with connect(self.root/'runtime/registries.sqlite3') as db:
            for table in REGISTRIES: self.assertEqual(db.execute(f'SELECT count(*) FROM {table}').fetchone()[0],0)

    def test_budget_denies_before_network_and_persists_usage(self):
        agent=self.agent();model=OfflineModel()
        budget=Budget(agent.store.repo.path,'0.001')
        with self.assertRaises(BudgetStop): budget.invoke(model,[HumanMessage(content='x')],{},100,agent.store)
        self.assertEqual(model.calls,0)
        budget=Budget(agent.store.repo.path)
        args=(model,[HumanMessage(content='x')],{},100,agent.store)
        budget.invoke(*args);budget.invoke(*args)
        self.assertEqual(model.calls,1)  # Durable response cache.
        self.assertEqual(budget.totals()['input_tokens'],10)
        self.assertEqual(budget.totals()['output_tokens'],5)
        with connect(agent.store.repo.path) as db:
            events=[r[0] for r in db.execute('SELECT event_type FROM execution_events')]
        self.assertIn('cache_hit',events)
        self.assertIn('llm_completed',events)

    def test_failed_request_blocks_further_spend_without_error_leak(self):
        agent=self.agent();budget=Budget(agent.store.repo.path)
        model=OfflineModel(failure=True)
        for _ in range(2):
            with self.assertRaises(BudgetStop): budget.invoke(model,[HumanMessage(content='x')],{},100,agent.store)
        self.assertEqual(model.calls,1)
        self.assertEqual(budget.totals()['unresolved'],1)
        with connect(agent.store.repo.path) as db:
            logs=str(db.execute('SELECT payload FROM execution_events').fetchall())
        self.assertNotIn('simulated credential',logs)

    def test_oversize_request_and_unknown_usage_stop(self):
        agent=self.agent();budget=Budget(agent.store.repo.path);model=OfflineModel()
        with self.assertRaises(BudgetStop): budget.invoke(model,[HumanMessage(content='x'*64000)],{},100,agent.store)
        self.assertEqual(model.calls,0)
        with self.assertRaises(BudgetStop): budget.invoke(OfflineModel(AIMessage(content='no usage')),[HumanMessage(content='x')],{},100,agent.store)
        self.assertEqual(budget.totals()['unresolved'],1)

    def test_repeated_measurement_and_composite_keys(self):
        agent=self.agent();agent.prepare()
        key=next(iter(agent.structured.datasets))
        fields=list(agent.structured.datasets[key]['profiles'])
        first=agent.structured.composite_key(key,fields[:2])
        self.assertEqual(first,agent.structured.composite_key(key,fields[:2]))
        with self.assertRaises(ValueError): agent.structured.composite_key(key,['unknown'])

    def test_snapshot_change_blocks_discovery(self):
        with (self.root/'data/sources/S02_revenue_cycle/billing.csv').open('a') as handle: handle.write('\n')
        with self.assertRaises(ValueError): self.agent().prepare()

    def test_full_langchain_tool_loop_is_bounded_and_tracked(self):
        agent=self.agent('A03')
        calls=[]
        class Model:
            def bind_tools(self,tools,**kwargs):
                def invoke(messages,**config):
                    calls.append(kwargs.get('tool_choice'))
                    final=kwargs.get('tool_choice')=='DiscoveryResult'
                    args=dict(findings=[],fields=[],associations=[],limitations=['Offline fake inference only']) if final else {'start':0,'limit':1}
                    return AIMessage(content='',tool_calls=[dict(name='DiscoveryResult' if final else 'pages',args=args,id=str(len(calls)))],
                        usage_metadata={'input_tokens':10,'output_tokens':5,'total_tokens':15})
                return SimpleNamespace(invoke=invoke)
        with patch.object(socket,'socket',side_effect=AssertionError('Offline only')):
            agent.run(Model(),Budget(agent.store.repo.path))
        self.assertEqual(len(calls),4)
        with connect(agent.store.repo.path) as db:
            events=[(t,json.loads(p)) for t,p in db.execute('SELECT event_type,payload FROM execution_events')]
        self.assertEqual(sum(t=='tool_started' for t,p in events),3)
        self.assertTrue(any(p.get('status')=='Completed' for t,p in events if t=='status'))

    def test_one_persisted_output_correction_without_rescanning(self):
        agent=self.agent('A03');agent.prepare()
        budget=Budget(agent.store.repo.path)
        invalid=AIMessage(content='',tool_calls=[dict(name='DiscoveryResult',args=dict(findings=[],fields=[],associations=[],limitations=[]),id='invalid')],
            usage_metadata={'input_tokens':10,'output_tokens':5,'total_tokens':15})
        budget.invoke(OfflineModel(invalid),[HumanMessage(content='prior invalid result')],{},100,agent.store)
        recovered=self.agent('A03')
        class Model:
            def bind_tools(self,tools,**kwargs):
                def invoke(*args,**config):
                    return invalid
                return SimpleNamespace(invoke=invoke)
        with patch.object(DiscoveryAgent,'prepare',side_effect=AssertionError('Do not rescan')):
            recovered.repair(Model(),budget)
        self.assertTrue(recovered.pages)
        with self.assertRaises(ValueError): self.agent('A03').repair(Model(),budget)
        with connect(agent.store.repo.path) as db:
            self.assertGreater(db.execute('SELECT count(*) FROM evidence_aliases').fetchone()[0],0)

    def test_dynamic_schema_rejects_combined_tags(self):
        agent=self.agent('A03');agent.prepare()
        from pydantic import ValidationError
        with self.assertRaises(ValidationError):
            agent.final_schema().model_validate(dict(findings=[dict(statement='test',evidence='e1,e2',source_quote='test',uncertainty='test')],
                fields=[],associations=[],limitations=[]))

    def test_invalid_items_quarantined_without_modifying_quotes(self):
        agent=self.agent('A03');agent.prepare()
        page=agent.pages[0];quote=page['text'].splitlines()[0]
        result=agent.accept_valid_items(DiscoveryResult(findings=[dict(statement='unsupported',evidence=page['evidence'],
            source_quote='fabricated quotation',uncertainty='test')],fields=[dict(evidence=page['evidence'],proposed_name='heading',
            source_quote=quote,raw_value=quote,value_type='text',uncertainty='test')],associations=[],limitations=[]))
        self.assertEqual(result.findings,[])
        self.assertEqual(len(result.fields),1)
        self.assertTrue(any('rejected' in note for note in result.limitations))

    def test_aggregate_claim_cannot_use_single_page(self):
        agent=self.agent('A03');agent.prepare()
        page=agent.pages[0]
        from ontoweave.discovery_agents import Finding
        with self.assertRaises(ValueError):
            agent.finding_evidence(Finding(statement='All claims are paid',evidence=page['evidence'],source_quote=page['text'][:20],uncertainty='test'))

    def test_targeted_page_supplement_adds_immutable_revision(self):
        agent=self.agent('A03');agent.prepare()
        original=DiscoveryResult(findings=[],fields=[],associations=[],limitations=['No fields in original test result'])
        agent.persist_result(original)
        prior=AIMessage(content='',tool_calls=[dict(name='DiscoveryResult',args=original.model_dump(),id='prior')],
            usage_metadata={'input_tokens':10,'output_tokens':5,'total_tokens':15})
        budget=Budget(agent.store.repo.path)
        budget.invoke(OfflineModel(prior),[HumanMessage(content='prior')],{},100,agent.store)
        recovered=self.agent('A03')
        class Model:
            def bind_tools(self,tools,**kwargs):
                def invoke(*args,**config):
                    fields=[]
                    for page in recovered.pages:
                        quote=page['text'].splitlines()[0]
                        fields.append(dict(evidence=page['evidence'],proposed_name='heading',source_quote=quote,
                            raw_value=quote,value_type='text',uncertainty='test'))
                    return AIMessage(content='',tool_calls=[dict(name='DiscoveryResult',args=dict(findings=[],fields=fields,associations=[],limitations=[]),id='supplement')],
                        usage_metadata={'input_tokens':10,'output_tokens':5,'total_tokens':15})
                return SimpleNamespace(invoke=invoke)
        result=recovered.supplement(Model(),budget)
        self.assertEqual(len(result.fields),len(recovered.pages))
        with connect(agent.store.repo.path) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM agent_result_revisions').fetchone()[0],2)
        with self.assertRaises(ValueError): self.agent('A03').supplement(Model(),budget)


if __name__=='__main__': unittest.main()
