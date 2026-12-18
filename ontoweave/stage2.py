"""Explicit offline or paid independent-agent runner; never runs on import."""
import argparse
import json
from pathlib import Path
from ontoweave.stage1 import initialize
from ontoweave.discovery_agents import DiscoveryAgent, live_model
from ontoweave.llm_budget import Budget


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--agent',choices=['A02','A03','A04'],required=True)
    parser.add_argument('--live',action='store_true',help='Enable bounded paid calls; default is deterministic inspection only')
    parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument('--target-usd',default='0.50')
    parser.add_argument('--repair-run',help='Correct one failed structured output using persisted observations; requires --live')
    parser.add_argument('--validate-run',help='Validate/quarantine a stored output offline; no LLM call')
    parser.add_argument('--supplement-run',help='One targeted A03 extraction for uncovered pages; requires --live')
    args=parser.parse_args()
    root=args.root.resolve()
    if args.repair_run and not args.live: parser.error('--repair-run requires --live')
    if args.validate_run and (args.live or args.repair_run): parser.error('--validate-run is offline only')
    if args.supplement_run and (not args.live or args.repair_run or args.validate_run): parser.error('--supplement-run requires --live and no other resume flag')
    saved_run=args.repair_run or args.validate_run or args.supplement_run
    info={'run_id':saved_run} if saved_run else initialize(root)
    agent=DiscoveryAgent(root,info['run_id'],args.agent)
    budget=Budget(agent.store.repo.path,args.target_usd)
    try:
        if args.validate_run:
            payload=agent.validate_saved().model_dump()
        elif args.live:
            model=live_model(root)
            result=agent.supplement(model,budget) if args.supplement_run else (agent.repair(model,budget) if args.repair_run else agent.run(model,budget))
            payload=result.model_dump()
        else:
            agent.prepare()
            agent.store.event('status',status='Skipped',phase='llm_disabled')
            payload={'mode':'offline','inference':'not executed'}
        report=dict(**info,agent=args.agent,mode='persisted_live_validation' if args.validate_run else ('live' if args.live else 'offline'),
            counts=agent.store.counts(),result=payload,cumulative_stage2_api=budget.totals(),
            observations=[dict(evidence=tag,evidence_type=e.evidence_type,locator=e.locator.model_dump(),
                content=e.observed_content if e.evidence_type!='page' else {'text_characters':len(e.observed_content['text'])})
                for tag,e in agent.store.evidence.items() if e.evidence_type in ('schema','event_profile','page')],
            evidence_references={tag:dict(evidence_id=e.evidence_id,asset_id=e.asset_id,
                locator=e.locator.model_dump()) for tag,e in agent.store.evidence.items() if tag in agent.exposed})
        output=root/'runtime'/('stage2_'+args.agent+'_'+info['run_id'].split(':')[1]+'.json')
        output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps({'run_id':info['run_id'],'agent':args.agent,'counts':report['counts'],
            'report':str(output),'cumulative_stage2_api':budget.totals()},indent=2))
    except Exception as exc:
        # SDK exceptions may contain request details; intentionally do not print them.
        print(json.dumps({'run_id':info['run_id'],'agent':args.agent,'status':'Failed','error_type':type(exc).__name__,
            'message':'Inspect safe execution events; no automatic retry','cumulative_stage2_api':budget.totals()},indent=2))
        return 1
    return 0


if __name__=='__main__':
    raise SystemExit(main())
