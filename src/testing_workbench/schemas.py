from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


Certainty = Literal["observed", "inferred", "unknown"]


class ContextFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str
    reason: str
    content: str
    original_characters: int = Field(ge=0)
    included_characters: int = Field(ge=0)

    @model_validator(mode="after")
    def included_length_must_match_content(self) -> "ContextFile":
        if self.included_characters != len(self.content):
            raise ValueError("included_characters must equal the included content length")
        if self.included_characters > self.original_characters:
            raise ValueError("included_characters cannot exceed original_characters")
        return self


class ProjectContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_name: str
    files: list[ContextFile]
    file_count: int = Field(ge=0)
    total_included_characters: int = Field(ge=0)
    limits: dict[str, int]
    warnings: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def totals_must_match_files(self) -> "ProjectContext":
        if self.file_count != len(self.files):
            raise ValueError("file_count must equal the number of context files")
        included = sum(item.included_characters for item in self.files)
        if self.total_included_characters != included:
            raise ValueError("total_included_characters must match context files")
        return self


class SourceReference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str
    reason: str


class EvidenceItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    certainty: Certainty = "observed"
    source_references: list[SourceReference] = Field(default_factory=list)

    @model_validator(mode="after")
    def supported_claims_require_sources(self) -> "EvidenceItem":
        if self.certainty != "unknown" and not self.source_references:
            raise ValueError("observed and inferred claims require source_references")
        return self


class ArchitectureComponent(EvidenceItem):

    name: str
    description: str


class Architecture(BaseModel):
    model_config = ConfigDict(extra="forbid")

    frontend: list[ArchitectureComponent] = Field(default_factory=list)
    backend: list[ArchitectureComponent] = Field(default_factory=list)
    database: list[ArchitectureComponent] = Field(default_factory=list)


class BusinessModule(EvidenceItem):

    name: str
    description: str
    related_features: list[str] = Field(default_factory=list)


class APIEndpoint(EvidenceItem):

    method: str
    path: str
    description: str
    authentication_required: bool | Literal["unknown"] = "unknown"
    request_fields: list[str] = Field(default_factory=list)
    response_summary: str


class UIPage(EvidenceItem):

    name: str
    route: str
    description: str
    user_actions: list[str] = Field(default_factory=list)


class BusinessFlow(EvidenceItem):

    name: str
    description: str
    steps: list[str] = Field(default_factory=list)


class PermissionRule(EvidenceItem):

    name: str
    description: str
    applies_to: list[str] = Field(default_factory=list)


class RiskArea(EvidenceItem):

    name: str
    description: str
    severity: Literal["high", "medium", "low", "unknown"] = "unknown"


class ProjectSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_name: str
    architecture: Architecture
    business_modules: list[BusinessModule] = Field(default_factory=list)
    api_endpoints: list[APIEndpoint] = Field(default_factory=list)
    ui_pages: list[UIPage] = Field(default_factory=list)
    business_flows: list[BusinessFlow] = Field(default_factory=list)
    permission_rules: list[PermissionRule] = Field(default_factory=list)
    risk_areas: list[RiskArea] = Field(default_factory=list)
    source_references: list[SourceReference] = Field(default_factory=list)
