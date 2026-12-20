"""Full bounded result projection, pagination and independently checked source cohorts."""
import json
from math import ceil


def projected_records(plan,result):
    projections={d.concept:d.properties for d in plan.display_properties};records=[]
    for concept,nodes in result['selections'].items():
        for node in sorted(nodes,key=lambda n:n['id']):
            props=node['props'];values=json.loads(props['values_json']);fields=projections.get(concept) or list(values)[:5]
            eids=result['entity_evidence'].get(node['id'],[])
            if not eids or any(eid not in result['citations'] for eid in eids):raise ValueError('Result projection lacks original evidence')
            records.append(dict(concept=concept,entity_id=node['id'],source_record_id=props['source_record_id'],values={field:values.get(field) for field in fields},evidence_ids=eids,locator=json.loads(props['locator_json'])))
    return records


def page_records(records,concept,page=1,page_size=25):
    if type(page)is not int or type(page_size)is not int or page<1 or not 1<=page_size<=100:raise ValueError('Pagination must use bounded positive integers')
    items=[r for r in records if r['concept']==concept];pages=max(1,ceil(len(items)/page_size))
    if page>pages:raise ValueError('Page is outside the verified result set')
    return dict(concept=concept,page=page,page_size=page_size,total_records=len(items),total_pages=pages,items=items[(page-1)*page_size:page*page_size])


def verify_answer_data(knowledge,plan,result,answer):
    from ontoweave.qa_retrieval import matches
    from ontoweave.qa_documents import verify_document_observations
    if answer['records']!=projected_records(plan,result):raise ValueError('Answer omitted, changed or duplicated verified records')
    for record in answer['records']:
        if record['entity_id'] not in {n['id'] for n in result['selections'][record['concept']]}:raise ValueError('Answer record is outside the selected scope')
    if getattr(knowledge,'material',None):
        # The active approved artifact has already been checked byte-for-byte
        # against live graph contents by ActiveKnowledge. This independent pass
        # checks query cohorts, not a five-row response preview.
        scopes=([(plan.root_concept,plan.filters,plan.filter_groups)] if plan.root_concept else [])+[(s.concept,s.filters,s.filter_groups) for s in plan.additional_scopes]
        from ontoweave.qa_request import primary_concepts
        primary=primary_concepts(plan,[c for c,_,_ in scopes])
        for concept,filters,groups in scopes:
            nodes=[n for n in knowledge.nodes.values() if n['kind']=='Entity' and n['props']['concept_key']==concept]
            expected={n['id'] for n in nodes if (not plan.source_ids or concept not in primary or n['props']['source_id'] in plan.source_ids) and matches(n,filters,knowledge.catalog,groups)}
            audit=result['selection_audit'][concept]
            if set(audit['examined_ids'])!={n['id'] for n in nodes} or set(audit['initial_selected_ids'])!=expected or audit['bound_exceeded']:raise ValueError('Requested record cohort is incomplete or from a different source scope')
            targeted=any(s.to_concept==concept for s in plan.traversals)
            narrowed=any(s.from_concept==concept and s.retain_sources!='all' for s in plan.traversals)
            if not targeted and not narrowed and {n['id'] for n in result['selections'][concept]}!=expected:raise ValueError('Verified answer lost requested records before pagination')
        for nodes in result['selections'].values():
            for n in nodes:
                original=knowledge.nodes.get(n['id'])
                if not original or original['kind']!='Entity' or any(n['props'][key]!=original['props'][key] for key in ('concept_key','values_json','source_record_id','locator_json')):raise ValueError('Selected record differs from immutable approved source instance')
    verify_document_observations(answer,knowledge,plan,result)
    totals={concept:len(nodes) for concept,nodes in result['selections'].items()}
    expected_pagination={concept:dict(total_records=count,total_pages=max(1,(count+plan.page_size-1)//plan.page_size),page_size=plan.page_size) for concept,count in totals.items()}
    if answer.get('pagination')!=expected_pagination:raise ValueError('Pagination totals do not match complete verified results')
    return dict(record_cohorts_verified=True,projected_records_verified=len(answer['records']),document_coverage=answer.get('document_coverage'),
        request_fidelity_validated=plan.request is not None,source_scope_validated=plan.request is not None,scope='bounded approved snapshot; no global person identity inferred')
