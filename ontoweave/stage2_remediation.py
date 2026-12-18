"""Offline Stage 2 remediation and inspection; no LLM or graph client."""
import argparse
import json
from pathlib import Path
from ontoweave.discovery_governance import DiscoveryGovernance
from ontoweave.sources import stable_id


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--show', action='store_true', help='Read the eligible bundle without replaying or saving a report')
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    root = args.root.resolve()
    governance = DiscoveryGovernance(root)
    bundle = governance.eligible_discovery(args.run_id) if args.show else governance.remediate(args.run_id)
    if args.show:
        print(json.dumps(bundle, ensure_ascii=False, indent=2))
    else:
        path = root / 'runtime' / (stable_id('stage2_remediation', args.run_id).replace(':', '_') + '.json')
        path.write_text(json.dumps(bundle, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps(dict(run_id=args.run_id, counts=bundle['counts'], report=str(path),
                             additional_api_calls=0, additional_api_cost_usd='0'), indent=2))


if __name__ == '__main__':
    main()
