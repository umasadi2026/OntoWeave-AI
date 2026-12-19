"""Command-line discovery and explicit human review; no graph publication commands."""
import argparse
import json
from pathlib import Path
from ontoweave.discovery_agents import live_model
from ontoweave.discovery_graph import DiscoveryWorkflow


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    sub=parser.add_subparsers(dest='command',required=True)
    start=sub.add_parser('start');start.add_argument('--live',action='store_true',required=True);start.add_argument('--thread')
    for name in ('status','show','resume','retry'):
        command=sub.add_parser(name);command.add_argument('thread')
        if name=='retry':command.add_argument('--live',action='store_true',required=True)
    review=sub.add_parser('review');review.add_argument('thread');review.add_argument('--version',type=int,required=True)
    review.add_argument('--hash',required=True);review.add_argument('--action',choices=['approve','correct','reject'],required=True)
    review.add_argument('--reviewer',required=True);review.add_argument('--corrections',type=Path)
    review.add_argument('--confirm-reviewed',action='store_true',required=True)
    args=parser.parse_args();root=args.root.resolve()
    workflow=DiscoveryWorkflow(root,model=live_model(root) if args.command in ('start','retry') else None)
    try:
        if args.command=='start':result=workflow.start(args.thread)
        elif args.command=='status':result=workflow.status(args.thread)
        elif args.command=='show':
            result=workflow.store.review_packet(args.thread)
            folder=root/'runtime/reviews';folder.mkdir(parents=True,exist_ok=True)
            prefix=workflow.store.thread_id(args.thread)+'_v'+str(result['version'])
            path=folder/(prefix+'_review.json')
            path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
            template=folder/(prefix+'_plan.json')
            if not template.exists():template.write_text(json.dumps(result['plan'],ensure_ascii=False,indent=2),encoding='utf-8')
            result=dict(thread_id=args.thread,version=result['version'],content_hash=result['content_hash'],review_packet=str(path),correction_template=str(template),approval_required=True)
        elif args.command=='review':
            correction=None
            if args.corrections:
                path=args.corrections.resolve(strict=True)
                if not path.is_relative_to(root/'runtime') or path.suffix.lower()!='.json':raise ValueError('Corrections must be a local runtime JSON file')
                if path.stat().st_size>100000:raise ValueError('Correction file exceeds size limit')
                correction=json.loads(path.read_text(encoding='utf-8'))
            decision=workflow.store.submit_decision(args.thread,args.version,args.hash,args.action,args.reviewer,correction)
            result=workflow.resume(args.thread,decision)
        elif args.command=='retry':result=workflow.retry_pending(args.thread)
        else:result=workflow.resume(args.thread)
        print(json.dumps(result,ensure_ascii=False,indent=2))
        return 0
    except Exception as exc:
        # Do not print SDK exceptions, request bodies, credentials or hidden reasoning.
        print(json.dumps(dict(status='Failed',error_type=type(exc).__name__,message='Inspect persisted execution events and checkpoint state; no automatic retry',stage3_usage=workflow.budget.totals())))
        return 1


if __name__=='__main__':raise SystemExit(main())
