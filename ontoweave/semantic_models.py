"""Declarative, evidence-linked A05 proposals; no executable queries or mappings."""
from typing import Literal
from pydantic import BaseModel,ConfigDict,Field


class Model(BaseModel):
    model_config=ConfigDict(extra='forbid')


class Citation(Model):
    evidence: str
    quote: str | None
    pointer: str | None


class Concept(Model):
    key: str
    name: str
    definition: str
    assets: list[str]=Field(min_length=1,max_length=12)
    citations: list[Citation]=Field(min_length=1,max_length=5)
    uncertainty: str


class Mapping(Model):
    key: str
    concept: str
    property_name: str
    asset: str
    field: str | None
    discovery_candidate: str | None
    transform: Literal['identity_v1','decimal_us_v1','date_iso_v1','unknown_v1']
    value_type: Literal['text','decimal','date','unknown']
    citations: list[Citation]=Field(min_length=1,max_length=5)
    uncertainty: str


class Relation(Model):
    key: str
    name: str
    from_concept: str
    to_concept: str
    discovery_candidate: str
    cardinality: Literal['one-to-one','one-to-many','many-to-one','many-to-many']
    citations: list[Citation]=Field(min_length=1,max_length=5)
    uncertainty: str


class EntityAssociation(Model):
    key: str
    members: list[str]=Field(min_length=2,max_length=5)
    discovery_candidate: str
    rationale: str
    citations: list[Citation]=Field(min_length=1,max_length=5)
    uncertainty: str


class SemanticRule(Model):
    key: str
    description: str
    relation: str | None
    citations: list[Citation]=Field(min_length=1,max_length=5)
    uncertainty: str


class ProposedFinding(Model):
    key: str
    statement: str
    scope: str
    citations: list[Citation]=Field(min_length=1,max_length=5)
    limitations: str


class PlanException(Model):
    key: str
    description: str
    affected: list[str]=Field(max_length=20)
    citations: list[Citation]=Field(min_length=1,max_length=5)
    recommended_action: str


class MappingPlan(Model):
    concepts: list[Concept]=Field(min_length=1,max_length=20)
    mappings: list[Mapping]=Field(min_length=1,max_length=100)
    relations: list[Relation]=Field(max_length=30)
    entity_associations: list[EntityAssociation]=Field(max_length=20)
    rules: list[SemanticRule]=Field(max_length=20)
    findings: list[ProposedFinding]=Field(max_length=10)
    exceptions: list[PlanException]=Field(max_length=30)
    limitations: list[str]=Field(min_length=1,max_length=20)
