from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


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

    path: str = Field(min_length=1)
    reason: str = Field(min_length=1)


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


TestType = Literal["functional", "exception", "boundary", "permission", "api", "ui"]
Priority = Literal["P0", "P1", "P2"]


class TestPoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    point_id: str = Field(min_length=4)
    module: str = Field(min_length=1)
    title: str = Field(min_length=1)
    test_type: TestType
    priority: Priority
    source_references: list[SourceReference]

    @field_validator("point_id")
    @classmethod
    def point_id_must_use_prefix(cls, value: str) -> str:
        if not value.startswith("TP-"):
            raise ValueError("point_id must start with TP-")
        return value


class TestCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_id: str = Field(min_length=4)
    module: str = Field(min_length=1)
    title: str = Field(min_length=1)
    priority: Priority
    test_type: TestType
    precondition: str = Field(min_length=1)
    steps: list[str] = Field(min_length=1)
    expected_result: str = Field(min_length=1)
    source_references: list[SourceReference] = Field(min_length=1)

    @field_validator("case_id")
    @classmethod
    def case_id_must_use_prefix(cls, value: str) -> str:
        if not value.startswith("TC-"):
            raise ValueError("case_id must start with TC-")
        return value

    @field_validator("steps")
    @classmethod
    def steps_must_not_be_blank(cls, value: list[str]) -> list[str]:
        if any(not step.strip() for step in value):
            raise ValueError("test steps cannot be blank")
        return value


class TestDesignResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    test_points: list[TestPoint] = Field(min_length=1)
    test_cases: list[TestCase] = Field(min_length=1)


class TestPointSet(BaseModel):
    model_config = ConfigDict(extra="forbid")

    test_points: list[TestPoint] = Field(min_length=1)


class TestCaseSet(BaseModel):
    model_config = ConfigDict(extra="forbid")

    test_cases: list[TestCase] = Field(min_length=1)


class InvalidSourceReference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: str = Field(min_length=1)
    path: str = Field(min_length=1)
    reason: str = Field(min_length=1)


class TestScope(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scope_name: str = Field(min_length=1)
    layers: list[Literal["frontend", "backend"]] = Field(min_length=1)
    test_types: list[TestType] = Field(min_length=1)
    max_modules: int = Field(gt=0)
    max_test_points: int = Field(gt=0)
    max_test_cases: int = Field(gt=0)
    max_steps_per_case: int = Field(gt=0)
    max_output_tokens: int = Field(gt=0, le=8192)


class ReviewReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    coverage_score: int = Field(ge=0, le=100)
    passed: bool
    missing_modules: list[str] = Field(default_factory=list)
    missing_scenarios: list[str] = Field(default_factory=list)
    duplicate_case_ids: list[str] = Field(default_factory=list)
    duplicate_point_ids: list[str] = Field(default_factory=list)
    duplicate_cases: list[str] = Field(default_factory=list)
    invalid_source_references: list[InvalidSourceReference] = Field(default_factory=list)
    revision_instructions: list[str] = Field(default_factory=list)
    revision_count: int = Field(default=0, ge=0, le=2)
    scope: TestScope | None = None
    out_of_scope: list[str] = Field(default_factory=list)
