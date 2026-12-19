"""Human-approved SQLite registries; source changes invalidate affected trust."""
import json
from ontoweave.repository import connect,initialize_registries,REGISTRIES
from ontoweave.semantic_agent import encoded
from ontoweave.sources import Sources,stable_id
from ontoweave.discovery_validation import json_pointer


class TrustedRegistry:
    def __init__(self,root):
        self.root=root.resolve();self.path=self.root/'runtime/registries.sqlite3'
        initialize_registries(self.path)
        with connect(self.path) as db:db.execute('CREATE TABLE IF NOT EXISTS registry_validity_events(event_id INTEGER PRIMARY KEY,registry TEXT NOT NULL,stable_id TEXT NOT NULL,version INTEGER NOT NULL,status TEXT NOT NULL,reason TEXT NOT NULL)')

    def valid_records(self):
        fingerprints={i['path']:i['fingerprint'] for i in Sources(self.root).inventory()}
        valid=[]
        with connect(self.path) as db:
            for table in REGISTRIES:
                latest=dict(db.execute(f'SELECT stable_id,max(version) FROM {table} GROUP BY stable_id'))
                for sid,version,payload in db.execute(f"SELECT stable_id,version,payload FROM {table} WHERE status='approved'").fetchall():
                    record=json.loads(payload)
                    if not record.get('fingerprints') or any(fingerprints.get(p)!=f for p,f in record['fingerprints'].items()):
                        db.execute(f"UPDATE {table} SET status='needs_review' WHERE stable_id=? AND version=?",(sid,version))
                        db.execute('INSERT INTO registry_validity_events(registry,stable_id,version,status,reason) VALUES (?,?,?,?,?)',
                            (table,sid,version,'needs_review','Supporting source fingerprint changed'))
                    elif version==latest[sid]:valid.append(dict(registry=table,stable_id=sid,version=version,knowledge=record.get('canonical',record['item'])))
        return valid

    def approve(self,store,thread,packet,decision):
        if store.decision(decision['decision_id'])!=decision:raise ValueError('Approval must use the unchanged persisted human decision')
        if decision['action']!='approve':raise ValueError('Only an explicit approval can write trusted registries')
        if (decision['thread_id'],decision['version'],decision['content_hash'])!=(thread,packet['version'],packet['content_hash']):raise ValueError('Approval does not bind this exact proposal')
        context=store.context(thread,packet);plan=context.validate(packet['plan']);info=store.thread(thread)
        if context.approval_blockers(plan):raise ValueError('Unresolved source-scope citation blockers prevent approval')
        groups=[('golden_entities',plan.entity_associations),('trusted_semantics',plan.concepts+plan.mappings+plan.relations+plan.rules),('validated_findings',plan.findings)]
        def dependencies(item):
            used={e['asset_id'] for e in context.citations(item)}
            for e in context.citations(item):
                if e['evidence_type']=='overlap':
                    measured=e['observed_content']
                    used.update(a['asset_id'] for a in context.assets.values() if a['physical_name'] in (measured['left'],measured['right']))
            used.update(context.assets[a]['asset_id'] for a in getattr(item,'assets',[]))
            if hasattr(item,'asset'):used.add(context.assets[item.asset]['asset_id'])
            references=[getattr(item,'discovery_candidate',None)]
            relation=next((r for r in plan.relations if r.key==getattr(item,'relation',None)),None)
            if relation:references.append(relation.discovery_candidate)
            for reference in filter(None,references):
                candidate=context.candidates[reference]['record']
                used.update(candidate.get('source_references',[]))
                used.update(candidate[k] for k in ('from_reference','to_reference') if candidate.get(k))
            return sorted(used)

        def identity(item):
            namespaces=[dict(source_id=context.records[aid]['source_id'],path=context.records[aid]['source_location'],
                physical_name=context.records[aid]['physical_name']) for aid in dependencies(item)]
            return dict(kind=type(item).__name__,sources=sorted(namespaces,key=encoded),
                name=getattr(item,'name',getattr(item,'property_name',getattr(item,'statement',getattr(item,'description',item.key)))))

        concept_ids={c.key:stable_id('trusted','trusted_semantics',identity(c)) for c in plan.concepts}
        relation_ids={r.key:stable_id('trusted','trusted_semantics',dict(identity(r),
            from_concept=concept_ids[r.from_concept],to_concept=concept_ids[r.to_concept])) for r in plan.relations}
        with connect(store.repo.path) as db:
            db.execute('ATTACH DATABASE ? AS trusted_registry',(str(self.path),))
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT 1 FROM review_applications WHERE decision_id=?',(decision['decision_id'],)).fetchone():return
            assigned={}
            for table,items in groups:
                for item in items:
                    evidence=context.citations(item)
                    evidence_ids=list(dict.fromkeys(e['evidence_id'] for e in evidence))
                    source_refs=dependencies(item)
                    fingerprints={context.records[aid]['source_location']:context.records[aid]['fingerprint'] for aid in source_refs}
                    data=item.model_dump()
                    resolved_citations=[dict(evidence_id=context.evidence[c.evidence]['evidence_id'],locator=context.evidence[c.evidence]['locator'],quote=c.quote,pointer=c.pointer) for c in item.citations]
                    canonical={k:v for k,v in data.items() if k!='key'}
                    canonical['citations']=[dict(source_id=context.evidence[c.evidence]['source_id'],
                        locator=context.evidence[c.evidence]['locator'],fingerprint=context.evidence[c.evidence]['fingerprint'],
                        quote=c.quote,pointer=c.pointer,observed_hash=stable_id('citation_value',
                            json_pointer(context.evidence[c.evidence]['observed_content'],c.pointer) if c.pointer is not None else c.quote)) for c in item.citations]
                    if 'assets' in canonical:canonical['assets']=[context.assets[a]['asset_id'] for a in item.assets]
                    if 'asset' in canonical:canonical['asset']=context.assets[item.asset]['asset_id']
                    if canonical.get('discovery_candidate'):canonical['discovery_candidate']=context.candidates[item.discovery_candidate]['record_id']
                    for key in ('concept','from_concept','to_concept'):
                        if key in canonical:canonical[key]=concept_ids[canonical[key]]
                    if canonical.get('relation'):canonical['relation']=relation_ids[canonical['relation']]
                    if 'members' in canonical:canonical['members']=[dict(source_id=context.evidence[a]['source_id'],locator=context.evidence[a]['locator']) for a in item.members]
                    payload=dict(item=data,manifest=packet['manifest'],citations=resolved_citations,fingerprints=fingerprints,
                        canonical=canonical,ontology_status='not published',proposal_hash=packet['content_hash'],run_id=info['run_id'],proposal_version=packet['version'])
                    # Stable identity derives from original source references and item purpose, not run-local aliases.
                    item_identity=identity(item)
                    for key in ('concept','from_concept','to_concept'):
                        if key in canonical:item_identity[key]=canonical[key]
                    if table=='golden_entities':
                        item_identity=dict(kind='entity_association',members=sorted([
                            dict(source_id=context.evidence[a]['source_id'],locator=context.evidence[a]['locator']) for a in item.members],key=encoded))
                    sid=stable_id('trusted',table,item_identity)
                    old=db.execute(f'SELECT version,payload,status FROM trusted_registry.{table} WHERE stable_id=? ORDER BY version DESC LIMIT 1',(sid,)).fetchone()
                    if old and json.loads(old[1]).get('canonical')==canonical and old[2]=='approved':
                        assigned[item.key]=dict(registry=table,stable_id=sid,version=old[0])
                        continue
                    version=1 if not old else old[0]+1
                    assigned[item.key]=dict(registry=table,stable_id=sid,version=version)
                    db.execute(f'INSERT INTO trusted_registry.{table} VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                        (sid,version,encoded(source_refs),encoded(evidence_ids),getattr(item,'uncertainty',getattr(item,'rationale','Human-reviewed evidence-linked finding')),
                         getattr(item,'scope',info['snapshot_id']),info['snapshot_id'],'approved',decision['reviewer'],decision['review_time'],
                         decision['decision_id'],str(packet['version']),encoded(payload)))
            db.execute('INSERT INTO approved_plan_bindings VALUES (?,?,?,?,?)',(thread,packet['version'],decision['decision_id'],packet['content_hash'],encoded(assigned)))
            db.execute('INSERT INTO review_applications VALUES (?,?,?)',(decision['decision_id'],'approved',decision['review_time']))
