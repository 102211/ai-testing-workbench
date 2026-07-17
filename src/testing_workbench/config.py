from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Literal

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "default.yaml"


class AppConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = "ai-testing-workbench"


class WorkspaceConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    allowed_parent: Path
    default_project: str = "realworld"
    max_file_size_kb: int = Field(default=50, gt=0, le=50)

    @field_validator("allowed_parent")
    @classmethod
    def allowed_parent_must_be_absolute(cls, value: Path) -> Path:
        if not value.is_absolute():
            raise ValueError("workspace.allowed_parent must be an absolute path")
        return value

    @field_validator("default_project")
    @classmethod
    def default_project_must_be_a_name(cls, value: str) -> str:
        if not value.strip() or "/" in value or "\\" in value or value in {".", ".."}:
            raise ValueError("workspace.default_project must be one directory name")
        return value.strip()


class ScannerConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ignored_directories: list[str]
    denied_file_patterns: list[str]


class ContextConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_files: int = Field(default=20, gt=0, le=30)
    max_chars_per_file: int = Field(default=5_000, gt=0, le=8_000)
    max_total_chars: int = Field(default=40_000, gt=0, le=80_000)


class LLMConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    timeout_seconds: float = Field(default=180.0, gt=0, le=600)
    max_retries: int = Field(default=2, ge=0, le=5)


class ReviewConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    passing_score: int = Field(default=85, ge=1, le=100)
    max_revisions: int = Field(default=2, ge=0, le=2)


class TestDesignConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scope_name: str = "full-project"
    layers: list[Literal["frontend", "backend"]] = Field(
        default_factory=lambda: ["frontend", "backend"], min_length=1
    )
    test_types: list[
        Literal["functional", "exception", "boundary", "permission", "api", "ui"]
    ] = Field(
        default_factory=lambda: [
            "functional",
            "exception",
            "boundary",
            "permission",
            "api",
            "ui",
        ],
        min_length=1,
    )
    max_modules: int = Field(default=10, gt=0, le=20)
    max_test_points: int = Field(default=30, gt=0, le=50)
    max_test_cases: int = Field(default=30, gt=0, le=50)
    max_steps_per_case: int = Field(default=10, gt=0, le=20)
    max_output_tokens: int = Field(default=4096, gt=0, le=8192)


class ArtifactsConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    root: Path = Path("artifacts")

    @field_validator("root")
    @classmethod
    def root_must_be_safe_and_relative(cls, value: Path) -> Path:
        if value.is_absolute() or ".." in value.parts:
            raise ValueError("artifacts.root must be a safe project-relative path")
        return value


class ModelConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str = "deepseek"
    api_key: SecretStr = SecretStr("")
    base_url: str = "https://api.deepseek.com"
    model: str = "deepseek-chat"

    @field_validator("base_url")
    @classmethod
    def base_url_must_be_http_url(cls, value: str) -> str:
        value = value.strip().rstrip("/")
        if not value.startswith(("https://", "http://")):
            raise ValueError("DEEPSEEK_BASE_URL must start with http:// or https://")
        return value

    @field_validator("model")
    @classmethod
    def model_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("DEEPSEEK_MODEL must not be blank")
        return value


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", arbitrary_types_allowed=True)

    app: AppConfig
    workspace: WorkspaceConfig
    scanner: ScannerConfig
    context: ContextConfig = Field(default_factory=ContextConfig)
    llm: LLMConfig = Field(default_factory=LLMConfig)
    review: ReviewConfig = Field(default_factory=ReviewConfig)
    test_design: TestDesignConfig = Field(default_factory=TestDesignConfig)
    artifacts: ArtifactsConfig
    model: ModelConfig
    project_root: Path
    log_level: str = "INFO"

    @property
    def artifact_root(self) -> Path:
        return (self.project_root / self.artifacts.root).resolve()

    @property
    def default_workspace(self) -> Path:
        return self.workspace.allowed_parent / self.workspace.default_project


def load_settings(
    config_path: str | Path | None = None,
    *,
    project_root: str | Path | None = None,
) -> Settings:
    """Load fixed YAML security settings and non-security .env values."""

    root = Path(project_root).resolve() if project_root else PROJECT_ROOT
    load_dotenv(root / ".env", override=False)

    path = Path(config_path).resolve() if config_path else root / "config" / "default.yaml"
    with path.open("r", encoding="utf-8") as config_file:
        raw: dict[str, Any] = yaml.safe_load(config_file) or {}

    # Environment variables intentionally cannot override path/security settings.
    raw["model"] = {
        "provider": "deepseek",
        "api_key": os.getenv("DEEPSEEK_API_KEY", ""),
        "base_url": os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        "model": os.getenv("DEEPSEEK_MODEL", "deepseek-chat"),
    }
    llm_values = dict(raw.get("llm") or {})
    if timeout := os.getenv("DEEPSEEK_TIMEOUT_SECONDS"):
        llm_values["timeout_seconds"] = timeout
    if max_retries := os.getenv("DEEPSEEK_MAX_RETRIES"):
        llm_values["max_retries"] = max_retries
    raw["llm"] = llm_values
    raw["project_root"] = root
    raw["log_level"] = os.getenv("WORKBENCH_LOG_LEVEL", "INFO")
    settings = Settings.model_validate(raw)

    artifact_root = settings.artifact_root
    try:
        artifact_root.relative_to(root)
    except ValueError as exc:
        raise ValueError("artifacts.root must resolve inside the workbench project") from exc
    return settings
