from __future__ import annotations

import json
from importlib.resources import files
from typing import Any

from pydantic import BaseModel

from testing_workbench.json_parser import parse_model_json
from testing_workbench.llm import TextLLM
from testing_workbench.scanner import ProjectScan
from testing_workbench.schemas import ProjectContext, ProjectSummary, SourceReference


class SourceReferenceError(ValueError):
    """Raised when analysis cites a file outside the supplied project context."""


def _load_system_prompt() -> str:
    prompt = files("testing_workbench.prompts").joinpath("project_analyzer.md")
    return prompt.read_text(encoding="utf-8")


def _iter_references(value: Any):
    if isinstance(value, SourceReference):
        yield value
        return
    if isinstance(value, BaseModel):
        for field_name in type(value).model_fields:
            yield from _iter_references(getattr(value, field_name))
        return
    if isinstance(value, dict):
        for item in value.values():
            yield from _iter_references(item)
        return
    if isinstance(value, (list, tuple)):
        for item in value:
            yield from _iter_references(item)


def validate_source_references(
    summary: ProjectSummary,
    project_context: ProjectContext,
) -> None:
    allowed_paths = {item.path for item in project_context.files}
    invalid = sorted(
        {
            reference.path
            for reference in _iter_references(summary)
            if reference.path not in allowed_paths
        },
        key=str.casefold,
    )
    if invalid:
        joined = ", ".join(invalid[:5])
        raise SourceReferenceError(
            f"project summary cites files absent from project context: {joined}"
        )


def bounded_project_manifest(
    project_manifest: dict[str, Any],
    project_context: ProjectContext,
) -> dict[str, Any]:
    scan = ProjectScan.model_validate(project_manifest)
    allowed = {item.path for item in project_context.files}
    data = scan.model_dump(mode="json")
    path_fields = (
        "manifests",
        "entry_points",
        "route_files",
        "controller_files",
        "model_files",
        "migration_files",
        "frontend_page_files",
        "component_files",
        "service_files",
        "test_files",
    )
    for field in path_fields:
        data[field] = [path for path in data[field] if path in allowed]
    data["package_scripts"] = {
        path: scripts
        for path, scripts in data["package_scripts"].items()
        if path in allowed
    }
    data["file_count"] = len(allowed)
    data["detected_directories"] = sorted(
        {
            directory
            for path in allowed
            for directory in [path.rpartition("/")[0]]
            if directory
        },
        key=str.casefold,
    )
    evidence_text = "\n".join(item.content for item in project_context.files).casefold()
    data["detected_frameworks"] = [
        framework
        for framework in data["detected_frameworks"]
        if framework.casefold() in evidence_text
    ]
    return data


def _user_prompt(project_manifest: dict[str, Any], project_context: ProjectContext) -> str:
    allowed_paths = sorted(
        (item.path for item in project_context.files),
        key=str.casefold,
    )
    payload = {
        "allowed_source_paths": allowed_paths,
        "project_manifest": bounded_project_manifest(project_manifest, project_context),
        "project_context": project_context.model_dump(mode="json"),
    }
    return (
        "Analyze only the following bounded project evidence and return one JSON object.\n"
        + json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    )


def analyze_project(
    project_manifest: dict[str, Any],
    project_context: ProjectContext | dict[str, Any],
    llm: TextLLM,
) -> ProjectSummary:
    context = (
        project_context
        if isinstance(project_context, ProjectContext)
        else ProjectContext.model_validate(project_context)
    )
    prompt = _user_prompt(project_manifest, context)
    system_prompt = _load_system_prompt()
    first_result = llm.complete(prompt, system_prompt=system_prompt, temperature=0.1)

    def repair(raw_text: str, error: Exception) -> str:
        repair_prompt = (
            "Repair the following response into valid JSON matching the requested schema. "
            "Return JSON only. Do not add facts or source paths.\n"
            f"Validation error type: {type(error).__name__}\n"
            f"Original response:\n{raw_text}"
        )
        return llm.complete(
            repair_prompt,
            system_prompt=system_prompt,
            temperature=0.0,
        ).text

    summary = parse_model_json(
        first_result.text,
        ProjectSummary,
        repair_callback=repair,
    )
    validate_source_references(summary, context)
    return summary
