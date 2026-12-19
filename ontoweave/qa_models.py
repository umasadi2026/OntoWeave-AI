"""A07 declarative retrieval plans: data selections, never executable queries."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Filter(Strict):
    property: str = Field(max_length=100)
    operator: Literal['eq', 'ne', 'contains', 'gte', 'lte', 'date_eq', 'date_gte', 'date_lte', 'is_missing']
    value: str | None = Field(default=None, max_length=200)


class Traversal(Strict):
    relation: str
    from_concept: str
    to_concept: str
    filters: list[Filter] = Field(default_factory=list, max_length=6)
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


class QuestionPlan(Strict):
    mode: Literal['structured', 'document', 'hybrid', 'unanswerable']
    root_concept: str | None = None
    additional_scopes: list[Scope] = Field(default_factory=list,max_length=2)
    filters: list[Filter] = Field(default_factory=list, max_length=6)
    traversals: list[Traversal] = Field(default_factory=list, max_length=6)
    measures: list[Measure] = Field(default_factory=list, max_length=8)
    display_properties: list[Display] = Field(default_factory=list, max_length=7)
    vector_query: str | None = Field(default=None, max_length=2000)
    clarification: str | None = Field(default=None, max_length=1000)


def validate_plan(plan, catalog):
    """Reject undeclared semantics, identity joins, unlimited traversal and invented arithmetic."""
    concepts = catalog['concepts']; relations = catalog['relations']
    def field(concept, name):
        if concept not in concepts or name not in concepts[concept]['properties']:
            raise ValueError('Unknown concept/property in question plan')
        return concepts[concept]['properties'][name]['type']
    def filters(concept, items):
        for item in items:
            kind = field(concept, item.property)
            if item.operator in ('gte', 'lte') and kind not in ('decimal', 'date'):
                raise ValueError('Ordered filters require an approved decimal or date mapping')
            if item.operator != 'is_missing' and item.value is None:
                raise ValueError('Filter value is required')
    if plan.mode == 'unanswerable':
        if not plan.clarification or plan.root_concept or plan.additional_scopes or plan.traversals or plan.measures or plan.vector_query:
            raise ValueError('Unsupported question must have an explanation and no retrieval actions')
        return plan
    selected = set(); depth = {}
    if plan.root_concept:
        if plan.root_concept not in concepts:raise ValueError('Unknown root concept')
        selected.add(plan.root_concept); depth[plan.root_concept] = 0
        filters(plan.root_concept, plan.filters)
    elif plan.mode != 'document' or plan.filters or plan.additional_scopes or plan.traversals or plan.measures:
        raise ValueError('Structured retrieval requires a root concept')
    for scope in plan.additional_scopes:
        if scope.concept not in concepts or scope.concept in selected:raise ValueError('Additional scopes must be distinct approved concepts')
        selected.add(scope.concept);depth[scope.concept]=0;filters(scope.concept,scope.filters)
    for step in plan.traversals:
        relation = relations.get(step.relation)
        if not relation or step.from_concept not in selected or step.to_concept in selected:
            raise ValueError('Traversal must extend a selected concept without cycles or implicit joins')
        if {step.from_concept, step.to_concept} != {relation['from_concept'], relation['to_concept']}:
            raise ValueError('Traversal endpoints differ from the approved relationship')
        if step.retain_sources!='all' and depth[step.from_concept]!=0:
            raise ValueError('Nested cohort restriction requires a different root; clarify rather than silently multiply/filter ancestors')
        depth[step.to_concept] = depth[step.from_concept] + 1
        if depth[step.to_concept] > 4:raise ValueError('Traversal exceeds four hops')
        selected.add(step.to_concept); filters(step.to_concept, step.filters)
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
    if plan.mode in ('document', 'hybrid') and not plan.vector_query:
        raise ValueError('Document retrieval requires a bounded search query')
    if plan.mode == 'structured' and plan.vector_query:raise ValueError('Inconsistent vector retrieval mode')
    return plan
