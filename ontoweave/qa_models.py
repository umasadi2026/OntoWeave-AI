"""A07 declarative retrieval plans: data selections, never executable queries."""
from typing import Literal
from collections import defaultdict,deque
from decimal import Decimal, InvalidOperation
from datetime import date, datetime
from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Filter(Strict):
    property: str = Field(max_length=100)
    operator: Literal['eq', 'ne', 'contains', 'starts_with', 'gte', 'lte', 'date_eq', 'date_gte', 'date_lte', 'is_missing']
    value: str | None = Field(default=None, max_length=200)
    case_sensitive: bool | None = None


class FilterGroup(Strict):
    junction: Literal['all','any']
    filters: list[Filter] = Field(min_length=1,max_length=6)


class Traversal(Strict):
    relation: str
    from_concept: str
    to_concept: str
    filters: list[Filter] = Field(default_factory=list, max_length=6)
    filter_groups: list[FilterGroup] = Field(default_factory=list,max_length=4)
    retain_sources: Literal['all', 'matched', 'unmatched'] = 'all'


class Measure(Strict):
    concept: str
    operation: Literal['count', 'count_distinct', 'sum', 'mean', 'min', 'max']
    property: str | None = None
    group_by: str | None = None


class Display(Strict):
    concept: str
    properties: list[str] = Field(max_length=10)


class Scope(Strict):
    concept: str
    filters: list[Filter] = Field(default_factory=list,max_length=6)
    filter_groups: list[FilterGroup] = Field(default_factory=list,max_length=4)


class DocumentRequest(Strict):
    concept: str
    fields: list[str] = Field(min_length=1,max_length=6)
    filters: list[Filter] = Field(default_factory=list,max_length=6)
    filter_groups: list[FilterGroup] = Field(default_factory=list,max_length=4)
    coverage: Literal['complete','relevant'] = 'complete'


class QueryRequest(Strict):
    """Immutable question interpretation, separate from the executable plan."""
    task: Literal['records','connections','document_content','hybrid','unanswerable']
    concepts: list[str] = Field(default_factory=list,max_length=3)
    answer_sources: list[str] = Field(default_factory=list,max_length=3)
    scopes: list[Scope] = Field(default_factory=list,max_length=3)
    fields: list[Display] = Field(default_factory=list,max_length=3)
    measures: list[Measure] = Field(default_factory=list,max_length=8)
    document: DocumentRequest | None = None
    exhaustive: bool = False
    allow_related_context: bool = True


class QuestionPlan(Strict):
    request: QueryRequest | None = None
    intent: Literal['records','connections'] = 'records'
    connection_concepts: list[str] = Field(default_factory=list,max_length=2)
    mode: Literal['structured', 'document', 'hybrid', 'unanswerable']
    root_concept: str | None = None
    additional_scopes: list[Scope] = Field(default_factory=list,max_length=2)
    filters: list[Filter] = Field(default_factory=list, max_length=6)
    filter_groups: list[FilterGroup] = Field(default_factory=list,max_length=4)
    source_ids: list[str] = Field(default_factory=list,max_length=3)
    document: DocumentRequest | None = None
    traversals: list[Traversal] = Field(default_factory=list, max_length=6)
    measures: list[Measure] = Field(default_factory=list, max_length=8)
    display_properties: list[Display] = Field(default_factory=list, max_length=7)
    vector_query: str | None = Field(default=None, max_length=2000)
    clarification: str | None = Field(default=None, max_length=1000)
    page_size: int = Field(default=25,ge=1,le=100)


def normalize_plan(plan,catalog):
    """Conjoin duplicate cohort declarations; never drop predicates or invent joins."""
    if plan.mode=='unanswerable':return plan.model_copy(deep=True)
    body=plan.model_dump();cohorts={};groups={};order=[];duplicates=set()
    if plan.request and not body['source_ids']:body['source_ids']=list(plan.request.answer_sources)
    # Explicit endpoints add a connection constraint even when the report label
    # says records. Promote to the stricter intent; never discard the endpoints.
    endpoints=list(dict.fromkeys(plan.connection_concepts))
    if endpoints==[plan.root_concept] and plan.intent=='records' and not plan.traversals:
        body['connection_concepts']=[]
    elif endpoints:body['intent']='connections';body['connection_concepts']=endpoints
    if plan.root_concept:cohorts[plan.root_concept]=list(plan.filters);groups[plan.root_concept]=list(plan.filter_groups)
    for scope in plan.additional_scopes:
        if scope.concept in cohorts:duplicates.add(scope.concept)
        if scope.concept not in cohorts:cohorts[scope.concept]=[];groups[scope.concept]=[];order.append(scope.concept)
        cohorts[scope.concept].extend(scope.filters)
        groups[scope.concept].extend(scope.filter_groups)
    for concept,items in cohorts.items():
        unique={(f.property,f.operator,f.value,f.case_sensitive):f for f in items};merged=list(unique.values())
        for prop in {f.property for f in merged}:
            if concept not in duplicates:continue
            predicates=[f for f in merged if f.property==prop]
            if any(f.value is None and f.operator!='is_missing' for f in predicates):raise ValueError('Filter value is required')
            kind=catalog.get('concepts',{}).get(concept,{}).get('properties',{}).get(prop,{}).get('type')
            def equality(value):
                if kind!='decimal':return value
                try:
                    result=Decimal(value)
                    if not result.is_finite():raise ValueError('Nonfinite scope value')
                    return result
                except (InvalidOperation,TypeError):raise ValueError('Invalid decimal scope value') from None
            eq={equality(f.value) for f in predicates if f.operator=='eq'}
            if len(eq)>1:raise ValueError('Contradictory duplicate concept equality filters')
            if any(f.operator=='is_missing' for f in predicates) and len(predicates)>1:raise ValueError('Conflicting missing-value scope')
            if eq:
                value=next(iter(eq))
                for f in predicates:
                    if (f.operator=='ne' and value==equality(f.value)) or (f.operator=='contains' and str(f.value).casefold() not in str(value).casefold()):raise ValueError('Contradictory duplicate concept filters')
            ordered=[f for f in predicates if f.operator in ('gte','lte','date_eq','date_gte','date_lte')]
            if ordered:
                temporal=kind=='date' or any(f.operator.startswith('date_') for f in ordered)
                def scalar(value):
                    try:
                        if temporal:
                            try:return date.fromisoformat(value)
                            except ValueError:return datetime.fromisoformat(value).date()
                        number=Decimal(value)
                        if not number.is_finite():raise ValueError('Nonfinite scope bound')
                        return number
                    except (ValueError,InvalidOperation,TypeError):raise ValueError('Unverifiable duplicate scope bound') from None
                lower=[scalar(f.value) for f in ordered if f.operator in ('gte','date_gte','date_eq')]
                upper=[scalar(f.value) for f in ordered if f.operator in ('lte','date_lte','date_eq')]
                if lower and upper and max(lower)>min(upper):raise ValueError('Contradictory duplicate scope bounds')
                if eq:
                    value=scalar(next(iter(eq)))
                    if (lower and value<max(lower)) or (upper and value>min(upper)):raise ValueError('Equality conflicts with duplicate scope bounds')
        cohorts[concept]=[f.model_dump() for f in merged]
    import json
    group_values={c:list({json.dumps(g.model_dump(),sort_keys=True):g.model_dump() for g in items}.values()) for c,items in groups.items()}
    if plan.root_concept:body['filters']=cohorts[plan.root_concept];body['filter_groups']=group_values[plan.root_concept]
    body['additional_scopes']=[dict(concept=c,filters=cohorts[c],filter_groups=group_values[c]) for c in order]
    # Repeating the exact same declarative traversal is idempotent, not a
    # second edge or an instruction to multiply financial rows.
    body['traversals']=list({tuple((t.relation,t.from_concept,t.to_concept,t.retain_sources,tuple(sorted({(f.property,f.operator,f.value,f.case_sensitive) for f in t.filters},key=repr)),json.dumps([g.model_dump() for g in t.filter_groups],sort_keys=True))):t.model_dump() for t in plan.traversals}.values())
    # A declarative forest need not arrive in execution order. Reorder existing
    # edges, and reverse only unconstrained associations whose endpoints may be
    # traversed either way. Never move a target predicate to a different concept
    # or reverse matched/unmatched source-retention semantics.
    pending=body['traversals'];ordered=[]
    selected=({plan.root_concept} if plan.root_concept else set())|{s['concept'] for s in body['additional_scopes']}
    while pending:
        index=next((i for i,t in enumerate(pending) if t['from_concept'] in selected),None)
        reverse=False
        if index is None:
            index=next((i for i,t in enumerate(pending) if t['to_concept'] in selected and not t['filters'] and not t['filter_groups'] and t['retain_sources']=='all'),None)
            reverse=index is not None
        if index is None:ordered.extend(pending);break
        step=pending.pop(index)
        if reverse:step['from_concept'],step['to_concept']=step['to_concept'],step['from_concept']
        ordered.append(step);selected.add(step['to_concept'])
    body['traversals']=ordered
    displays={}
    for display in plan.display_properties:
        displays.setdefault(display.concept,[])
        displays[display.concept]=list(dict.fromkeys(displays[display.concept]+display.properties))
    body['display_properties']=[dict(concept=c,properties=props) for c,props in displays.items()]
    return QuestionPlan.model_validate(body)


def validate_plan(plan, catalog):
    """Reject undeclared semantics, identity joins, unlimited traversal and invented arithmetic."""
    for item in [plan]+list(plan.additional_scopes)+list(plan.traversals)+([plan.document] if plan.document else []):
        if len(item.filters)+sum(len(g.filters) for g in item.filter_groups)>24:raise ValueError('Filter expression exceeds 24 literal terms before normalization')
    plan=normalize_plan(plan,catalog)
    concepts = catalog['concepts']; relations = catalog['relations']
    def field(concept, name):
        if concept not in concepts or name not in concepts[concept]['properties']:
            raise ValueError(f'Unknown approved property {concept}.{name} in question plan')
        return concepts[concept]['properties'][name]['type']
    def filters(concept, items, groups=()):
        if len(items)+sum(len(g.filters) for g in groups)>24:raise ValueError('Filter expression exceeds 24 literal terms')
        items=list(items)+[f for g in groups for f in g.filters]
        for item in items:
            kind = field(concept, item.property)
            if item.operator in ('gte', 'lte') and kind not in ('decimal', 'date'):
                raise ValueError('Ordered filters require an approved decimal or date mapping')
            if item.operator != 'is_missing' and item.value is None:
                raise ValueError('Filter value is required')
            if item.operator in ('contains','starts_with') and (kind!='text' or not item.value):raise ValueError('Literal text matching needs a nonempty value and an approved text property')
    if plan.mode == 'unanswerable':
        if not plan.clarification or plan.root_concept or plan.additional_scopes or plan.traversals or plan.measures or plan.vector_query or plan.connection_concepts or plan.intent!='records' or plan.filter_groups or plan.document:
            raise ValueError('Unsupported question must have an explanation and no retrieval actions')
        if plan.request:
            from ontoweave.qa_request import validate_request_plan
            validate_request_plan(plan.request,plan,catalog)
        return plan
    selected = set(); roots=[];parent={};adjacency=defaultdict(list)
    def component(key):
        while parent[key]!=key:key=parent[key]
        return key
    if plan.root_concept:
        if plan.root_concept not in concepts:raise ValueError('Unknown root concept')
        selected.add(plan.root_concept);roots.append(plan.root_concept);parent[plan.root_concept]=plan.root_concept
        filters(plan.root_concept, plan.filters,plan.filter_groups)
    elif plan.mode != 'document' or plan.filters or plan.additional_scopes or plan.traversals or plan.measures:
        raise ValueError('Structured retrieval requires a root concept')
    for scope in plan.additional_scopes:
        if scope.concept not in concepts or scope.concept in selected:raise ValueError('Additional scopes must be distinct approved concepts')
        selected.add(scope.concept);roots.append(scope.concept);parent[scope.concept]=scope.concept;filters(scope.concept,scope.filters,scope.filter_groups)
    for step in plan.traversals:
        relation = relations.get(step.relation)
        if not relation:raise ValueError('Traversal must use an approved relationship key')
        if step.from_concept not in selected:
            raise ValueError(f'Traversal source {step.from_concept} is not selected; selected concepts are {sorted(selected)}. Supply an executable approved route without reversing target predicates or source-retention constraints.')
        if {step.from_concept, step.to_concept} != {relation['from_concept'], relation['to_concept']}:
            raise ValueError('Traversal endpoints differ from the approved relationship')
        if step.to_concept not in parent:parent[step.to_concept]=step.to_concept
        left,right=component(step.from_concept),component(step.to_concept)
        if left==right:raise ValueError('Traversal contains a cycle or duplicate concept-pair join; use distinct scopes without implicit identity joins')
        parent[right]=left
        adjacency[step.from_concept].append(step.to_concept);adjacency[step.to_concept].append(step.from_concept)
        selected.add(step.to_concept); filters(step.to_concept, step.filters,step.filter_groups)
    # Selection is not a cycle: approved edges may connect separately declared
    # cohorts. Prove acyclicity above, then enforce depth from each actual anchor.
    depths={}
    for root in roots:
        if root in depths:continue
        queue=deque([(root,0)])
        while queue:
            node,depth=queue.popleft()
            if node in depths:continue
            if depth>4:raise ValueError('Traversal exceeds four hops')
            depths[node]=depth
            queue.extend((neighbor,depth+1) for neighbor in adjacency[node] if neighbor not in depths)
    for step in plan.traversals:
        if step.retain_sources!='all' and depths[step.from_concept]!=0:
            raise ValueError('Nested cohort restriction requires a different root; clarify rather than silently multiply/filter ancestors')
    if plan.intent=='connections':
        if len(set(plan.connection_concepts))!=2:raise ValueError('Connection intent requires two distinct approved endpoint concepts')
        first,last=plan.connection_concepts
        if first not in selected or last not in selected or component(first)!=component(last):raise ValueError('Requested connection endpoints are disconnected; select a continuous approved relationship route, not unrelated branches')
        queue=deque([(first,0)]);seen=set()
        while queue:
            node,depth=queue.popleft()
            if node in seen:continue
            seen.add(node)
            if node==last:
                if depth>4:raise ValueError('Requested connection route exceeds four hops')
                break
            queue.extend((neighbor,depth+1) for neighbor in adjacency[node] if neighbor not in seen)
    elif plan.connection_concepts:raise ValueError('Connection endpoints require connection intent')
    for measure in plan.measures:
        if measure.concept not in selected:raise ValueError('Measure has no selected source-record grain')
        if measure.operation != 'count':
            kind = field(measure.concept, measure.property)
            if measure.operation != 'count_distinct' and kind != 'decimal':
                raise ValueError('Arithmetic requires an approved decimal property')
        if measure.group_by:field(measure.concept, measure.group_by)
    if len(plan.display_properties) > 7:raise ValueError('Too many display concepts')
    if len({d.concept for d in plan.display_properties})!=len(plan.display_properties):raise ValueError('Duplicate display concept')
    for display in plan.display_properties:
        concept,names=display.concept,display.properties
        if concept not in selected or len(names) > 10:raise ValueError('Invalid display scope')
        for name in names:field(concept, name)
    if plan.mode in ('document', 'hybrid') and not plan.vector_query and not (plan.document and plan.document.coverage=='complete'):
        raise ValueError('Document retrieval requires a bounded search query')
    if plan.mode == 'structured' and plan.vector_query:raise ValueError('Inconsistent vector retrieval mode')
    if plan.source_ids and set(plan.source_ids)-set(catalog.get('source_ids',[])):raise ValueError('Plan source scope is outside the approved snapshot')
    if plan.document:
        if plan.mode not in ('document','hybrid'):raise ValueError('Original document evidence requires document/hybrid mode')
        from ontoweave.qa_request import validate_document_request
        validate_document_request(plan.document,catalog)
    if plan.request:
        from ontoweave.qa_request import validate_request_plan
        validate_request_plan(plan.request,plan,catalog)
    return plan
