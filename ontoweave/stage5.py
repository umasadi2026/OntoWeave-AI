"""CLI client for UI-independent A07 / WF02 services."""
import argparse
import json
from pathlib import Path
from ontoweave.graphrag_graph import QuestionWorkflow, QuestionStore


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    sub=parser.add_subparsers(dest='command',required=True)
    ask=sub.add_parser('ask');ask.add_argument('question');ask.add_argument('--budget',default='0.50');ask.add_argument('--full',action='store_true')
    show=sub.add_parser('show');show.add_argument('question_id');show.add_argument('--full',action='store_true')
    resume=sub.add_parser('resume');resume.add_argument('question_id');resume.add_argument('--full',action='store_true')
    page=sub.add_parser('page');page.add_argument('question_id');page.add_argument('--concept',required=True);page.add_argument('--page',type=int,default=1);page.add_argument('--page-size',type=int,default=25);page.add_argument('--section',choices=['records','documents'],default='records')
    args=parser.parse_args()
    try:
        if args.command=='page':
            from ontoweave.qa_retrieval import readonly
            from ontoweave.qa_answer_validation import page_records
            with readonly(args.root/'runtime/questions.sqlite3') as db:row=db.execute("SELECT payload FROM question_artifacts WHERE question_id=? AND name='verified_answer'",(args.question_id,)).fetchone()
            if not row:raise ValueError('Verified question not found')
            answer=json.loads(row[0])
            if not answer.get('verification',{}).get('read_only'):raise ValueError('Question result lacks verification')
            if args.section=='records':
                if args.concept not in answer.get('pagination',{}):raise ValueError('This historical result has no complete verified pagination for that concept')
                items=answer['records']
            else:
                if args.concept!=(answer.get('plan',{}).get('document') or {}).get('concept'):raise ValueError('Document concept is outside the saved request')
                items=answer.get('document_statements',[])
            result=page_records(items,args.concept,args.page,args.page_size)
            result.update(question_id=args.question_id,graph_version=answer['graph_version'],document_coverage=answer.get('document_coverage'),historical_saved_result=True)
            print(json.dumps(result,ensure_ascii=False,indent=2));return 0
        if args.command=='ask':result=QuestionWorkflow(args.root,budget_target=args.budget).ask(args.question)
        elif args.command=='resume':result=QuestionWorkflow(args.root).resume(args.question_id)
        else:result=QuestionStore(args.root,args.question_id).get('verified_answer')
        if not args.full:result={k:result[k] for k in ('question_id','status','question','answer','graph_version','verification','usage','trace_ref')}
        print(json.dumps(result,ensure_ascii=False,indent=2));return 0
    except Exception as exc:
        print(json.dumps(dict(status='Failed',error_type=type(exc).__name__,message='Inspect persisted question events/checkpoint; no automatic retry, graph write or ungrounded fallback.')));return 1


if __name__=='__main__':raise SystemExit(main())
