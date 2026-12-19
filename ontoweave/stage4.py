"""Explicit Stage 4 publication; there are no knowledge-approval commands here."""
import argparse,json
from pathlib import Path
from ontoweave.ontology_publisher import OntologyPublisher,immutable_json
from ontoweave.publication_plan import document_link_contract
from ontoweave.discovery_graph import DiscoveryWorkflow


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    sub=parser.add_subparsers(dest='command',required=True)
    prepare=sub.add_parser('prepare');prepare.add_argument('--thread',required=True)
    contract=sub.add_parser('document-contract');contract.add_argument('--thread',required=True);contract.add_argument('--target-concept',required=True)
    publish=sub.add_parser('publish');publish.add_argument('--thread',required=True);publish.add_argument('--live',action='store_true',required=True)
    args=parser.parse_args();root=args.root.resolve()
    try:
        if args.command=='document-contract':
            result=document_link_contract(root,args.thread,args.target_concept)
            path=root/'runtime/contracts'/(result['contract_hash'].split(':')[1]+'.json');immutable_json(path,result)
            result=dict(path=str(path),status=result['status'],hash=result['contract_hash'],candidates=len(result['candidates']),approval_id=None)
        elif args.command=='prepare':
            material=OntologyPublisher(root).prepare(args.thread)
            result=dict(version=material['ontology']['version'],nodes=len(material['nodes']),relationships=len(material['edges']),chunks=len(material['chunks']),status='Prepared, not published')
        else:
            workflow=DiscoveryWorkflow(root)
            current=workflow.status(args.thread)
            if current['state'].get('review_status')!='Approved' or current['state'].get('proposal_version')!=4:raise ValueError('Workflow is not at approved Version 4')
            with workflow.graph() as graph:
                graph.update_state(workflow.config(args.thread),dict(publication_requested=True),as_node='human_review')
                graph.invoke(None,workflow.config(args.thread))
            result=workflow.status(args.thread)
        print(json.dumps(result,ensure_ascii=False,indent=2));return 0
    except Exception as exc:
        print(json.dumps(dict(status='Failed',error_type=type(exc).__name__,message='Inspect local publication events; no automatic retry or activation on failure.')));return 1


if __name__=='__main__':raise SystemExit(main())
