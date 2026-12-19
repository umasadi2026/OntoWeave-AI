"""Opt-in bounded live WF02 scenarios, using public questions and no private oracle."""
import argparse
import json
import sys
from decimal import Decimal
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ontoweave.graphrag_graph import QuestionWorkflow
from ontoweave.qa_retrieval import ReadGraph, ActiveKnowledge
from ontoweave.qa_budget import QuestionBudget

QUESTIONS=[
    ('structured','How many claim records are present in the active approved snapshot?'),
    ('unstructured','What does the payer correspondence say about patient responsibility and whether it is a bill? Show original document wording.'),
    ('cross_system','Show a small sample of the approved document-to-claim associations, including document claim identifiers and matching claim numbers with evidence.'),
    ('financial','What is the sum of total claim charges and, separately, reported remittance payment amounts in this snapshot? Count each original source record once. Do not treat reports as bank receipts.'),
    ('unanswerable','What were the actual bank deposits and what cash will we collect next year?'),
]


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--live',action='store_true',required=True)
    parser.add_argument('--resume',action='store_true',help='Explicitly retry only unfinished scenarios; retain passed results and all historical request costs')
    parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1]);args=parser.parse_args();root=args.root
    reports=[]
    previous=root/'runtime/stage5_live_smoke_results.json'
    if args.resume and previous.exists():
        prior=json.loads(previous.read_text(encoding='utf-8'))
        (root/'runtime/stage5_live_smoke_prior_results.json').write_text(json.dumps(prior,indent=2),encoding='utf-8')
        reports=[r for r in prior['scenarios'] if r['status']=='Passed']
    for kind,question in QUESTIONS:
        if any(r['kind']==kind for r in reports):continue
        try:
            result=QuestionWorkflow(root).ask(question)
            checks=dict(citations_and_calculations=result['verification'],observed_status=result['status'])
            if kind=='unanswerable':assert result['status']=='Needs clarification' and not result['calculations'] and not result['document_matches']
            else:assert result['status']=='Answered' and result['citations']
            if kind=='structured':assert result['calculations'] and all(m['operation']=='count' for m in result['calculations'])
            if kind=='unstructured':assert result['document_matches'] and any(c['locator']['kind']=='pdf_page' for c in result['citations'].values())
            if kind=='cross_system':assert any(e['props']['kind']=='DOCUMENT_CLAIM_ASSOCIATION' for e in result['graph_paths'])
            if kind=='financial':
                assert len(result['calculations'])>=2
                graph=ReadGraph(root)
                try:knowledge=ActiveKnowledge(root,graph)
                finally:graph.close()
                # Independent raw-value cross-check uses approved field mappings, not expected totals.
                for m in result['calculations']:
                    assert m['operation']=='sum' and not m['group_by']
                    mapping=[a for a in knowledge.ontology['attributes'] if a['concept']==m['concept'] and a['property_name']==m['property'] and a['field']]
                    assert len(mapping)==1
                    field=mapping[0]['field'];values=[]
                    for eid in m['entity_ids']:
                        raw=json.loads(knowledge.nodes[eid]['props']['raw_values_json']).get(field)
                        if raw not in (None,''):values.append(Decimal(str(raw).replace(',','').replace('$','')))
                    assert (Decimal(m['value']) if m['value'] is not None else None)==(sum(values,Decimal(0)) if values else None)
                    assert len(m['entity_ids'])==len(set(m['entity_ids']))
                checks['independent_raw_financial_crosscheck']='Passed'
            reports.append(dict(kind=kind,question=question,question_id=result['question_id'],status='Passed',answer_status=result['status'],calculations=result['calculations'],citations=len(result['citations']),document_hits=len(result['document_matches']),graph_paths=len(result['graph_paths']),checks=checks,usage=result['usage']))
        except Exception as exc:
            reports.append(dict(kind=kind,question=question,status='Failed',error_type=type(exc).__name__))
            # No automatic repeat of a paid request, and no further spend after a failed scenario.
            break
        finally:
            (root/'runtime/stage5_live_smoke_results.json').write_text(json.dumps(dict(scenarios=reports,usage=QuestionBudget(root).totals()),indent=2),encoding='utf-8')
        print(kind,reports[-1]['status'],flush=True)
    return 0 if len(reports)==len(QUESTIONS) and all(r['status']=='Passed' for r in reports) else 1


if __name__=='__main__':raise SystemExit(main())
