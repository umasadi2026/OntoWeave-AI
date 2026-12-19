"""Separately approved document associations; offline preparation precedes execution."""
import argparse
import copy
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from ontoweave.sources import stable_id, fingerprint
from ontoweave.repository import connect
from ontoweave.contracts import now
from ontoweave.publication_plan import approved_input, compile_publication, EMBED_MODEL, DIMENSIONS
from ontoweave.ontology_publisher import immutable_json
from ontoweave.publication_embeddings import EmbeddingBudget
from ontoweave.publication_graph import GraphPublisher


def load_contract(root, expected):
    contract=json.loads((Path(root)/'runtime/eob_claim_link_contract_v2.json').read_text(encoding='utf-8'))
    body=dict(contract); body.pop('contract_hash')
    if stable_id('eob_claim_execution_contract',body)!=expected or contract['contract_hash']!=expected:
        raise ValueError('Contract differs from explicitly approved hash')
    return contract


def approval_path(root):
    return Path(root)/'runtime/document_link_approval.json'


def record_decision(root,decision):
    """Append-only application audit; never overwrite a previous reviewer decision."""
    with connect(Path(root)/'runtime/document_link_decisions.sqlite3') as db:
        db.execute('CREATE TABLE IF NOT EXISTS decisions(id TEXT PRIMARY KEY, payload TEXT NOT NULL)')
        db.execute('INSERT OR IGNORE INTO decisions VALUES (?,?)',(decision['decision_id'],json.dumps(decision,sort_keys=True)))
        if db.execute('SELECT payload FROM decisions WHERE id=?',(decision['decision_id'],)).fetchone()[0]!=json.dumps(decision,sort_keys=True):raise ValueError('Decision collision')


def verify_decision(root,decision):
    path=(Path(root)/'runtime/document_link_decisions.sqlite3').resolve()
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
        row=db.execute('SELECT payload FROM decisions WHERE id=?',(decision['decision_id'],)).fetchone()
    if not row or json.loads(row[0])!=decision:raise ValueError('Persisted human decision missing or changed')


def prepare(root, thread, expected):
    root=Path(root); c=load_contract(root,expected)
    approval=json.loads(approval_path(root).read_text(encoding='utf-8'))
    verify_decision(root,approval)
    if approval['contract_hash']!=expected or approval['action']!='approve' or not approval['reviewer']:
        raise ValueError('Separate human contract approval required')
    _,packet,info,decision,_,context=approved_input(root,thread)
    if (packet['content_hash'],info['snapshot_id'],decision['decision_id'])!=(c['parent_proposal_hash'],c['source_snapshot_id'],c['parent_approval_id']):
        raise ValueError('Parent approval/snapshot changed')
    base=compile_publication(root,thread)
    if base['ontology']['version']!=c['base_publication_version']:raise ValueError('Base version mismatch')
    material=copy.deepcopy(base); nodes={n['id']:n for n in material['nodes']}
    evidence={r['evidence_id']:r for r in context.records.values() if 'evidence_id' in r}
    assets={r['asset_id']:r for r in context.assets.values()}
    for asset in assets.values():
        path=(root/asset['source_location']).resolve()
        if not path.is_relative_to(root.resolve()/'data/sources') or fingerprint(path)!=asset['fingerprint']:raise ValueError('Original source bytes changed')
    candidates=c['candidates']; seen=set(); pairs=set()
    definition=stable_id('document_relationship',expected)
    nodes[definition]=dict(id=definition,kind='Relationship',props=dict(kind='Relationship',name=c['relationship']['name'],definition_json=json.dumps(c['relationship']),approved=True,contract_hash=expected,contract_approval_id=approval['decision_id']))
    for item in candidates:
        doc,target=item['document_entity_id'],item['claim_entity_id']
        if doc in seen or (doc,target) in pairs:raise ValueError('Duplicate/ambiguous document association')
        seen.add(doc); pairs.add((doc,target))
        for prefix,key in [('document',doc),('claim',target)]:
            props=nodes[key]['props']
            if nodes[key]['kind']!='Entity' or props['source_record_id']!=item[prefix+'_source_record_id'] or props['concept_id']!=item[prefix+'_concept_id']:
                raise ValueError('Endpoint identity mismatch')
        for prefix in ('document','target'):
            aid=item[prefix+'_asset_id']
            if assets[aid]['fingerprint']!=item[prefix+'_fingerprint']:raise ValueError('Source fingerprint changed')
        for eid,locator in zip(item['page_evidence_ids'],item['page_locators']):
            e=evidence[eid]
            if e['locator']!=locator or item['verbatim_claim_quote'] not in e['observed_content'].get('text','') or item['observed_claim_reference'] not in item['verbatim_claim_quote']:raise ValueError('Document citation mismatch')
        for eid,locator in zip(item['target_evidence_ids'],item['target_locators']):
            e=evidence[eid]
            if e['locator']!=locator or e['observed_content'].get(item['target_field'])!=item['observed_claim_reference']:raise ValueError('Target citation mismatch')
        matches={json.dumps(r['locator'],sort_keys=True) for r in evidence.values() if r.get('asset_id')==item['target_asset_id'] and isinstance(r.get('observed_content'),dict) and r['observed_content'].get(item['target_field'])==item['observed_claim_reference']}
        if len(matches)!=1:raise ValueError('Target match is missing or nonunique')
        if len(item['page_evidence_ids'])!=len(item['page_locators']) or not item['page_evidence_ids'] or len(item['target_evidence_ids'])!=len(item['target_locators']) or not item['target_evidence_ids']:raise ValueError('Incomplete citations')
        props=dict(kind=c['relationship']['kind'],semantic_id=definition,contract_hash=expected,contract_approval_id=approval['decision_id'],candidate_id=item['candidate_id'],evidence_ids=item['page_evidence_ids']+item['target_evidence_ids'],identity_merge=False,cash_receipt=False)
        edge=dict(id=stable_id('document_association',expected,item['document_source_record_id'],item['claim_source_record_id'],props['evidence_ids']),start=doc,end=target,props=props)
        material['edges'].append(edge)
    if len(pairs)!=c['execution_acceptance']['expected_association_pairs']:raise ValueError('Candidate count mismatch')
    material['nodes']=sorted(nodes.values(),key=lambda n:n['id'])
    ontology=material['ontology']; ontology['version']=stable_id('publication',base['ontology']['version'],expected,approval['decision_id'],'document-links-v1')
    ontology['document_link_status']='Separately approved associations; execution requires manifest authorization'
    ontology['document_link_contract']=c; ontology['document_link_approval']=approval
    ontology['relationships'].append(dict(key=definition,**c['relationship']))
    material.pop('content_hash'); material['content_hash']=stable_id('compiled_content',material)
    vectors={}
    with closing(sqlite3.connect((root/'runtime/stage4_usage.sqlite3').resolve().as_uri()+'?mode=ro',uri=True)) as db:
        for chunk in material['chunks']:
            key=stable_id('embedding',EMBED_MODEL,DIMENSIONS,chunk['text'])
            row=db.execute('SELECT vector FROM embedding_cache WHERE cache_key=? AND model=? AND dimensions=?',(key,EMBED_MODEL,DIMENSIONS)).fetchone()
            if not row:raise ValueError('Cached vector missing; API calls forbidden')
            vectors[chunk['id']]=EmbeddingBudget.validate(json.loads(row[0]))
    manifest=dict(status='Dry run only; publication disabled',contract_hash=expected,contract_approval_id=approval['decision_id'],base_version=c['base_publication_version'],version=ontology['version'],content_hash=material['content_hash'],nodes=len(material['nodes']),relationships=len(material['edges']),new_source_entities=0,association_pairs=[list(pair) for pair in sorted(pairs)],cached_vectors=len(vectors))
    manifest['manifest_hash']=stable_id('document_link_manifest',manifest)
    return material,vectors,manifest


def execution_event(root,manifest,status):
    with connect(Path(root)/'runtime/document_link_decisions.sqlite3') as db:
        db.execute('CREATE TABLE IF NOT EXISTS execution_events(id INTEGER PRIMARY KEY, manifest_hash TEXT NOT NULL, status TEXT NOT NULL, timestamp TEXT NOT NULL)')
        db.execute('INSERT INTO execution_events(manifest_hash,status,timestamp) VALUES (?,?,?)',(manifest['manifest_hash'],status,now()))


def execute(root,thread,expected,manifest_hash,*,graph=None):
    # An independent persisted authorization is mandatory; contract approval cannot trigger writes.
    auth=json.loads((Path(root)/'runtime/document_link_execution_authorization.json').read_text(encoding='utf-8'))
    verify_decision(root,auth)
    if auth.get('action')!='execute' or auth.get('manifest_hash')!=manifest_hash or not auth.get('reviewer'):raise ValueError('Explicit execution authorization required')
    material,vectors,manifest=prepare(root,thread,expected)
    if manifest['manifest_hash']!=manifest_hash:raise ValueError('Reviewed manifest changed')
    suffix=manifest['version'].split(':')[1]
    immutable_json(Path(root)/'runtime/ontologies'/(suffix+'.json'),material['ontology'])
    immutable_json(Path(root)/'runtime/publications'/(suffix+'.json'),material)
    execution_event(root,manifest,'Started')
    owned=graph is None; graph=graph or GraphPublisher(root)
    try:
        previous=graph.active()
        if previous not in (manifest['base_version'],manifest['version']):raise ValueError('Active graph changed')
        graph.preflight(manifest['version'])
        if previous!=manifest['version']:graph.stage(material,vectors)
        graph.validate(material,vectors)
        hits=graph.retrieve(manifest['version'],next(iter(vectors.values())),5,require_active=False)
        if not any(h['id']==material['chunks'][0]['id'] for h in hits):raise ValueError('Vector retrieval failed')
        verify_decision(root,auth)
        if prepare(root,thread,expected)[2]!=manifest:raise ValueError('Approval or source changed before activation')
        graph.activate(material,vectors,previous)
        immutable_json(Path(root)/'runtime/document_link_execution_receipt.json',dict(manifest=manifest,authorization=auth))
        execution_event(root,manifest,'Completed')
        return manifest
    except Exception:
        execution_event(root,manifest,'Failed')
        raise
    finally:
        if owned:graph.close()


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1]);parser.add_argument('--thread',required=True);parser.add_argument('--contract-hash',required=True)
    parser.add_argument('command',choices=['dry-run','authorize-execution','execute']);parser.add_argument('--manifest-hash');parser.add_argument('--reviewer');parser.add_argument('--confirm-reviewed-manifest',action='store_true')
    args=parser.parse_args()
    if args.command=='dry-run':
        material,_,manifest=prepare(args.root,args.thread,args.contract_hash)
        immutable_json(args.root/'runtime/document_link_dry_run.json',manifest)
        immutable_json(args.root/'runtime/document_link_proposed_publication.json',material)
        print(json.dumps(manifest,indent=2))
    elif args.command=='authorize-execution':
        if not args.reviewer or not args.confirm_reviewed_manifest or not args.manifest_hash:parser.error('Explicit reviewer, manifest hash and --confirm-reviewed-manifest required')
        manifest=prepare(args.root,args.thread,args.contract_hash)[2]
        if manifest['manifest_hash']!=args.manifest_hash:raise ValueError('Manifest hash mismatch')
        auth=dict(action='execute',reviewer=args.reviewer,manifest_hash=args.manifest_hash,contract_hash=args.contract_hash,timestamp=now())
        auth['decision_id']=stable_id('document_link_execution_authorization',auth)
        immutable_json(args.root/'runtime/document_link_execution_authorization.json',auth);record_decision(args.root,auth)
        print(json.dumps(auth,indent=2))
    else:
        if not args.manifest_hash:parser.error('--manifest-hash required')
        print(json.dumps(execute(args.root,args.thread,args.contract_hash,args.manifest_hash),indent=2))


if __name__=='__main__':main()
