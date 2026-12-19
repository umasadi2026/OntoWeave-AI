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
    args=parser.parse_args()
    try:
        if args.command=='ask':result=QuestionWorkflow(args.root,budget_target=args.budget).ask(args.question)
        elif args.command=='resume':result=QuestionWorkflow(args.root).resume(args.question_id)
        else:result=QuestionStore(args.root,args.question_id).get('verified_answer')
        if not args.full:result={k:result[k] for k in ('question_id','status','question','answer','graph_version','verification','usage','trace_ref')}
        print(json.dumps(result,ensure_ascii=False,indent=2));return 0
    except Exception as exc:
        print(json.dumps(dict(status='Failed',error_type=type(exc).__name__,message='Inspect persisted question events/checkpoint; no automatic retry, graph write or ungrounded fallback.')));return 1


if __name__=='__main__':raise SystemExit(main())
