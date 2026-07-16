from __future__ import annotations

import json
from importlib.resources import files
from typing import Any

from testing_workbench.analyzer import bounded_project_manifest
from testing_workbench.json_parser import parse_model_json
from testing_workbench.llm import TextLLM
from testing_workbench.schemas import (
    ProjectContext,
    ProjectSummary,
    TestCaseSet,
    TestDesignResult,
    TestPointSet,
    TestScope,
)


def _load_prompt() -> str:
    return (
        files("testing_workbench.prompts")
        .joinpath("test_designer.md")
        .read_text(encoding="utf-8")
    )


def _apply_scope(result: TestDesignResult, scope: TestScope) -> TestDesignResult:
    allowed_types = set(scope.test_types)
    matching_points = [
        item for item in result.test_points if item.test_type in allowed_types
    ]
    matching_cases = [
        item for item in result.test_cases if item.test_type in allowed_types
    ]
    module_order = list(
        dict.fromkeys(
            item.module for item in [*matching_points, *matching_cases]
        )
    )
    allowed_modules = set(module_order[: scope.max_modules])
    points = [
        item for item in matching_points if item.module in allowed_modules
    ][: scope.max_test_points]
    cases = [
        item.model_copy(update={"steps": item.steps[: scope.max_steps_per_case]})
        for item in matching_cases
        if item.module in allowed_modules
    ][: scope.max_test_cases]
    if not points or not cases:
        raise ValueError("model output did not contain tests inside the configured scope")
    return TestDesignResult.model_validate(
        {
            "test_points": [item.model_dump(mode="json") for item in points],
            "test_cases": [item.model_dump(mode="json") for item in cases],
        }
    )


def design_tests(
    project_manifest: dict[str, Any],
    project_context: ProjectContext | dict[str, Any],
    project_summary: ProjectSummary | dict[str, Any],
    *,
    revision_count: int,
    revision_instructions: list[str] | None,
    previous_test_points: TestPointSet | dict[str, Any] | None,
    previous_test_cases: TestCaseSet | dict[str, Any] | None,
    test_scope: TestScope | dict[str, Any],
    llm: TextLLM,
) -> TestDesignResult:
    context = ProjectContext.model_validate(project_context)
    summary = ProjectSummary.model_validate(project_summary)
    scope = TestScope.model_validate(test_scope)
    if not 0 <= revision_count <= 2:
        raise ValueError("revision_count must be between 0 and 2")
    if revision_count > 0 and (previous_test_points is None or previous_test_cases is None):
        raise ValueError("revision rounds require previous test assets")

    points = (
        TestPointSet.model_validate(previous_test_points).model_dump(mode="json")
        if previous_test_points is not None
        else None
    )
    cases = (
        TestCaseSet.model_validate(previous_test_cases).model_dump(mode="json")
        if previous_test_cases is not None
        else None
    )
    payload = {
        "revision_count": revision_count,
        "revision_instructions": revision_instructions or [],
        "test_scope": scope.model_dump(mode="json"),
        "allowed_source_paths": sorted(item.path for item in context.files),
        "project_manifest": bounded_project_manifest(project_manifest, context),
        "project_summary": summary.model_dump(mode="json"),
        "previous_test_points": points,
        "previous_test_cases": cases,
    }
    system_prompt = _load_prompt()
    result = llm.complete(
        "Design tests from this bounded input and return one JSON object.\n"
        + json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
        system_prompt=system_prompt,
        temperature=0.1,
        max_tokens=scope.max_output_tokens,
    )

    def repair(raw_text: str, error: Exception) -> str:
        prompt = (
            "Repair this test design into valid JSON matching the required schema. "
            "Return JSON only and do not add source paths.\n"
            f"Validation error type: {type(error).__name__}\n"
            f"Original response:\n{raw_text}"
        )
        return llm.complete(
            prompt,
            system_prompt=system_prompt,
            temperature=0.0,
            max_tokens=scope.max_output_tokens,
        ).text

    parsed = parse_model_json(
        result.text,
        TestDesignResult,
        repair_callback=repair,
    )
    return _apply_scope(parsed, scope)
