"""TS01: observations, proposals and exceptions remain separate records."""
from datetime import datetime, timezone
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: str = Field(min_length=1)
    version: int = Field(default=1, ge=1)


class SourceAsset(Record):
    asset_id: str
    source_id: Literal["S01", "S02", "S03"]
    physical_name: str
    physical_type: str
    source_location: str
    record_count: int | None = Field(default=None, ge=0)
    fingerprint: str
    discovery_timestamp: str = Field(default_factory=now)


class AttributeMetadata(Record):
    attribute_id: str
    asset_id: str
    original_field_name: str
    declared_type: str | None = None
    inferred_type: str | None = None
    nullable: bool | None = None
    declared_constraints: list[str] = Field(default_factory=list)
    profile_statistics: dict[str, Any] = Field(default_factory=dict)
    value_patterns: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(min_length=1)


class Locator(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["sqlite_record", "sqlite_schema", "csv_row", "csv_header", "pdf_page", "file"]
    path: str = Field(min_length=1)
    table: str | None = None
    record_key: dict[str, Any] | None = None
    physical_row: int | None = Field(default=None, ge=1)
    page: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def required_coordinates(self):
        from pathlib import PurePosixPath
        path = PurePosixPath(self.path)
        if path.is_absolute() or ".." in path.parts or "\\" in self.path or ":" in self.path:
            raise ValueError("Locator must be a safe relative source path")
        if self.kind.startswith("sqlite_") and not self.table:
            raise ValueError("SQLite locator requires table")
        if self.kind == "sqlite_record" and not self.record_key:
            raise ValueError("SQLite record requires observed record key")
        if self.kind == "csv_row" and self.physical_row is None:
            raise ValueError("CSV record requires physical row")
        if self.kind == "pdf_page" and self.page is None:
            raise ValueError("PDF evidence requires page")
        return self


class EvidenceRecord(Record):
    evidence_id: str
    agent_id: Literal["A01", "A02", "A03", "A04", "A05", "A06", "A07"]
    source_id: Literal["S01", "S02", "S03"]
    asset_id: str
    evidence_type: str
    locator: Locator
    observed_content: dict[str, Any] | list[Any] | str
    extraction_method: str
    fingerprint: str
    timestamp: str = Field(default_factory=now)


class RelationshipCandidate(Record):
    relationship_id: str
    from_reference: str
    to_reference: str
    relationship_type: str
    cardinality: str = "unknown"
    discovery_method: str
    evidence_ids: list[str] = Field(min_length=1)
    confidence_rationale: str
    status: Literal["proposed", "rejected"] = "proposed"


class SemanticCandidate(Record):
    candidate_id: str
    candidate_type: str
    proposed_business_name: str
    definition: str
    source_references: list[str] = Field(min_length=1)
    evidence_ids: list[str] = Field(min_length=1)
    confidence_rationale: str
    status: Literal["proposed", "rejected"] = "proposed"


class KnowledgeException(Record):
    exception_id: str
    exception_type: str
    description: str
    affected_references: list[str] = Field(min_length=1)
    evidence_ids: list[str] = Field(min_length=1)
    recommended_action: str
    resolution_status: Literal["open", "resolved", "rejected", "superseded"] = "open"
