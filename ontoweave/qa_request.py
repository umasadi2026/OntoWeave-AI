"""Question-bound intent/source/constraint fidelity. No business-specific aliases."""
import json
from collections import defaultdict


def predicates(filters,groups=()):
    """Canonical conjunction of ALL/ANY groups; never flatten an OR into AND."""
    def atom(f):
        case=f.case_sensitive
        if case is None:case=f.operator not in ('contains','starts_with')
        return json.dumps([f.property,f.operator,f.value,case],ensure_ascii=False)
    all_terms={atom(f) for f in filters};any_groups=set()
    for group in groups:
        terms={atom(f) for f in group.filters}
        if group.junction=='all':all_terms.update(terms)
        else:any_groups.add(tuple(sorted(terms)))
    return dict(all=sorted(all_terms),any=sorted(any_groups))


def request_signature(request):
    body=request.model_dump()
    for key in ('concepts','answer_sources'):body[key]=sorted(set(body[key]))
    body['scopes']=sorted((dict(concept=s.concept,predicates=predicates(s.filters,s.filter_groups)) for s in request.scopes),key=lambda s:s['concept'])
    body['fields']=sorted((dict(concept=d.concept,properties=sorted(set(d.properties))) for d in request.fields),key=lambda d:d['concept'])
    body['measures']=sorted(body['measures'],key=lambda m:json.dumps(m,sort_keys=True))
    if request.document:
        body['document']=dict(concept=request.document.concept,fields=sorted(set(request.document.fields)),coverage=request.document.coverage,predicates=predicates(request.document.filters,request.document.filter_groups))
    return json.dumps(body,sort_keys=True,ensure_ascii=False)


def validate_document_request(doc,catalog):
    info=catalog.get('document_evidence',{}).get(doc.concept)
    if not info:raise ValueError('Document content must use a concept with approved original page evidence')
    labels=set(info['labels'])
    if any(label not in labels for label in doc.fields):raise ValueError('Requested document label is absent from the published evidence inventory')
    terms=doc.filters+[f for g in doc.filter_groups for f in g.filters]
    if len(terms)>24:raise ValueError('Document filter exceeds 24 literal terms')
    for f in terms:
        if f.property not in labels:raise ValueError('Document filter must name an observed page label, not a property from another system')
        if f.operator not in ('eq','ne','contains','starts_with','is_missing'):raise ValueError('Document observations support literal text predicates only; no inferred financial arithmetic')
        if f.operator!='is_missing' and (f.value is None or (f.operator in ('contains','starts_with') and not f.value)):raise ValueError('Document predicate needs an explicit literal value')


def validate_request(request,catalog):
    concepts=set(catalog['concepts'])
    if len(set(request.concepts))!=len(request.concepts) or set(request.concepts)-concepts:raise ValueError('Question request must name distinct approved concepts')
    if request.task!='unanswerable' and not request.concepts:raise ValueError('Question request requires an approved concept')
    if request.task=='connections' and len(request.concepts)!=2:raise ValueError('Relationship request requires two requested endpoint concepts')
    if set(request.answer_sources)-set(catalog.get('source_ids',[])):raise ValueError('Requested source scope is not in the approved snapshot')
    if request.document:
        validate_document_request(request.document,catalog)
        if request.task not in ('document_content','hybrid'):raise ValueError('Document evidence request must preserve document/hybrid task')
        if request.document.concept not in request.concepts:raise ValueError('Document concept is not a requested concept')
        if request.exhaustive and request.document.coverage!='complete':raise ValueError('Exhaustive document request requires complete scoped page coverage')
        allowed=set(catalog['document_evidence'][request.document.concept]['source_ids'])
        if request.answer_sources and ((request.task=='document_content' and not set(request.answer_sources)<=allowed) or not set(request.answer_sources)&allowed):raise ValueError('Primary document answers cannot switch away from their original source system')
    elif request.task in ('document_content','hybrid'):raise ValueError('Document task requires explicit original-evidence request')
    if len({s.concept for s in request.scopes})!=len(request.scopes):raise ValueError('Question request scopes must be distinct')
    # Validate requested fields/predicates using the same approved type rules,
    # without constructing a relationship or inventing a field mapping.
    from ontoweave.qa_models import QuestionPlan,validate_plan
    for scope in request.scopes:
        if scope.concept not in request.concepts:raise ValueError('Question filter scope is outside the requested concepts')
        validate_plan(QuestionPlan(mode='structured',root_concept=scope.concept,filters=scope.filters,filter_groups=scope.filter_groups),catalog)
    for display in request.fields:
        if display.concept not in request.concepts:raise ValueError('Question projection is outside the requested concepts')
        validate_plan(QuestionPlan(mode='structured',root_concept=display.concept,display_properties=[display]),catalog)
    for measure in request.measures:
        if measure.concept not in request.concepts:raise ValueError('Requested financial grain is outside requested concepts')
        validate_plan(QuestionPlan(mode='structured',root_concept=measure.concept,measures=[measure]),catalog)


def validate_request_plan(request,plan,catalog):
    validate_request(request,catalog)
    if request.task=='unanswerable':
        if plan.mode!='unanswerable':raise ValueError('Unsupported request cannot be silently converted to another question')
        return
    if plan.mode=='unanswerable':raise ValueError('Invalid internal plan is not evidence of business ambiguity; retain the locked request')
    if plan.root_concept not in request.concepts:raise ValueError('Plan substituted a requested endpoint with a different concept')
    if set(plan.source_ids)!=set(request.answer_sources):raise ValueError('Plan changed the locked answer source scope')
    if request.task=='connections':
        if plan.intent!='connections' or set(plan.connection_concepts)!=set(request.concepts):raise ValueError('Plan changed the requested relationship endpoints')
    elif request.task=='records' and (plan.intent!='records' or plan.connection_concepts or plan.traversals):
        raise ValueError('A record request cannot acquire an unrequested relationship route')
    if request.task in ('document_content','hybrid'):
        if plan.mode not in ('document','hybrid') or plan.document is None:raise ValueError('Document question must retrieve original page evidence, not substitute related structured fields')
        if plan.document.model_dump()!=request.document.model_dump():raise ValueError('Plan changed requested document fields, conditions or coverage')
        if request.task=='document_content' and plan.measures:raise ValueError('Quoted document observations cannot become unapproved financial calculations')
    elif plan.document:raise ValueError('Plan introduced unrequested document content')
    requested=set(request.concepts)
    selected={plan.root_concept}|{s.concept for s in plan.additional_scopes}|{s.to_concept for s in plan.traversals}
    if not requested<=selected:raise ValueError('Plan omitted a requested concept')
    if sorted((m.model_dump() for m in plan.measures),key=lambda m:json.dumps(m,sort_keys=True))!=sorted((m.model_dump() for m in request.measures),key=lambda m:json.dumps(m,sort_keys=True)):
        raise ValueError('Plan changed the requested measures or financial calculation grain')
    if any(s.concept not in requested for s in plan.additional_scopes) or any(d.concept not in requested for d in plan.display_properties):
        raise ValueError('Plan introduced an unrequested answer concept or substituted another source')
    adjacency=defaultdict(set)
    for step in plan.traversals:
        adjacency[step.from_concept].add(step.to_concept);adjacency[step.to_concept].add(step.from_concept)
    if any(len(neighbors)==1 and concept not in requested for concept,neighbors in adjacency.items()):raise ValueError('Plan added an unrelated branch instead of preserving the requested source route')
    actual=defaultdict(lambda:dict(filters=[],groups=[]))
    for concept,filters,groups in [(plan.root_concept,plan.filters,plan.filter_groups)]+[(s.concept,s.filters,s.filter_groups) for s in plan.additional_scopes]+[(s.to_concept,s.filters,s.filter_groups) for s in plan.traversals]:
        actual[concept]['filters'].extend(filters);actual[concept]['groups'].extend(groups)
    wanted={s.concept:predicates(s.filters,s.filter_groups) for s in request.scopes}
    empty=predicates([])
    for concept,expression in actual.items():
        if predicates(expression['filters'],expression['groups'])!=wanted.get(concept,empty):raise ValueError('Plan changed locked predicate operators, literals or AND/OR meaning')
        if request.document and request.document.coverage=='complete' and concept==request.document.concept:
            terms=expression['filters']+[f for g in expression['groups'] for f in g.filters]
            if any(catalog['concepts'][concept]['properties'][f.property].get('unknown',0)>0 for f in terms):raise ValueError('Sparse graph fields cannot establish exhaustive document conditions; use original-page predicates')
    if any(concept not in actual and expr!=empty for concept,expr in wanted.items()):raise ValueError('Plan omitted a requested filter scope')
    projected={d.concept:set(d.properties) for d in plan.display_properties}
    for display in request.fields:
        if not set(display.properties)<=projected.get(display.concept,set()):raise ValueError('Plan omitted requested output fields')


def primary_concepts(plan,default_concepts=()):
    if not plan.document:return set(plan.request.concepts if plan.request else default_concepts)
    concepts={plan.document.concept}
    if plan.request and plan.request.task=='hybrid':
        concepts.update(d.concept for d in plan.request.fields)
        concepts.update(m.concept for m in plan.request.measures)
    return concepts
