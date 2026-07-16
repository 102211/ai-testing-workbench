from __future__ import annotations

import json
from collections import Counter
from importlib.resources import files
from typing import Any

from testing_workbench.json_parser import parse_model_json
from testing_workbench.llm import TextLLM
from testing_workbench.schemas import (
    InvalidSourceReference,
    ProjectContext,
    ProjectSummary,
    ReviewReport,
    TestCaseSet,
    TestPointSet,
    TestScope,
)


def _load_prompt() -> str:
    return (
        files("testing_workbench.prompts")
        .joinpath("test_reviewer.md")
        .read_text(encoding="utf-8")
    )


def _duplicates(values: list[str]) -> list[str]:
    counts = Counter(values)
    return sorted(value for value, count in counts.items() if count > 1)


def _invalid_sources(
    points: TestPointSet,
    cases: TestCaseSet,
    context: ProjectContext,
) -> list[InvalidSourceReference]:
    allowed = {item.path for item in context.files}
    invalid: list[InvalidSourceReference] = []
    for item in [*points.test_points, *cases.test_cases]:
        item_id = getattr(item, "point_id", None) or getattr(item, "case_id")
        for reference in item.source_references:
            if reference.path not in allowed:
                invalid.append(
                    InvalidSourceReference(
                        item_id=item_id,
                        path=reference.path,
                        reason="来源路径不存在于 project_context",
                    )
                )
    return invalid


def _merge_invalid_sources(
    first: list[InvalidSourceReference],
    second: list[InvalidSourceReference],
) -> list[InvalidSourceReference]:
    merged: dict[tuple[str, str], InvalidSourceReference] = {}
    for item in [*first, *second]:
        merged[(item.item_id, item.path)] = item
    return sorted(merged.values(), key=lambda item: (item.item_id, item.path))


def review_tests(
    project_context: ProjectContext | dict[str, Any],
    project_summary: ProjectSummary | dict[str, Any],
    test_points: TestPointSet | dict[str, Any],
    test_cases: TestCaseSet | dict[str, Any],
    *,
    revision_count: int,
    passing_score: int,
    test_scope: TestScope | dict[str, Any],
    llm: TextLLM,
) -> ReviewReport:
    context = ProjectContext.model_validate(project_context)
    summary = ProjectSummary.model_validate(project_summary)
    points = TestPointSet.model_validate(test_points)
    cases = TestCaseSet.model_validate(test_cases)
    scope = TestScope.model_validate(test_scope)
    allowed = {item.path: item for item in context.files}
    cited_paths = {
        reference.path
        for item in [*points.test_points, *cases.test_cases]
        for reference in item.source_references
        if reference.path in allowed
    }
    payload = {
        "revision_count": revision_count,
        "passing_score": passing_score,
        "test_scope": scope.model_dump(mode="json"),
        "project_summary": summary.model_dump(mode="json"),
        "test_points": points.model_dump(mode="json"),
        "test_cases": cases.model_dump(mode="json"),
        "allowed_source_paths": sorted(allowed),
        "source_evidence": [
            allowed[path].model_dump(mode="json") for path in sorted(cited_paths)
        ],
    }
    system_prompt = _load_prompt()
    result = llm.complete(
        "Review this test design and return one JSON object.\n"
        + json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
        system_prompt=system_prompt,
        temperature=0.1,
        max_tokens=min(scope.max_output_tokens, 2048),
    )

    def repair(raw_text: str, error: Exception) -> str:
        prompt = (
            "Repair this review into valid JSON matching the required schema. "
            "Return JSON only.\n"
            f"Validation error type: {type(error).__name__}\n"
            f"Original response:\n{raw_text}"
        )
        return llm.complete(
            prompt,
            system_prompt=system_prompt,
            temperature=0.0,
            max_tokens=min(scope.max_output_tokens, 2048),
        ).text

    report = parse_model_json(result.text, ReviewReport, repair_callback=repair)
    duplicate_case_ids = sorted(
        set(report.duplicate_case_ids)
        | set(_duplicates([item.case_id for item in cases.test_cases]))
    )
    duplicate_point_ids = sorted(
        set(report.duplicate_point_ids)
        | set(_duplicates([item.point_id for item in points.test_points]))
    )
    invalid_sources = _merge_invalid_sources(
        report.invalid_source_references,
        _invalid_sources(points, cases, context),
    )
    instructions = list(dict.fromkeys(report.revision_instructions))
    if duplicate_case_ids and "修复重复的测试用例 ID" not in instructions:
        instructions.append("修复重复的测试用例 ID")
    if duplicate_point_ids and "修复重复的测试点 ID" not in instructions:
        instructions.append("修复重复的测试点 ID")
    if invalid_sources and "修复不属于 project_context 的来源引用" not in instructions:
        instructions.append("修复不属于 project_context 的来源引用")

    blocking_issue = bool(duplicate_case_ids or duplicate_point_ids or invalid_sources)
    score = (
        min(report.coverage_score, passing_score - 1)
        if blocking_issue
        else report.coverage_score
    )
    passed = score >= passing_score
    if not passed and not instructions:
        instructions.append("根据缺失模块和场景补充测试设计")
    all_layers = {"frontend", "backend"}
    all_types = {"functional", "exception", "boundary", "permission", "api", "ui"}
    out_of_scope = [
        *(f"layer:{value}" for value in sorted(all_layers - set(scope.layers))),
        *(f"test_type:{value}" for value in sorted(all_types - set(scope.test_types))),
    ]
    return ReviewReport.model_validate(
        {
            **report.model_dump(mode="json"),
            "coverage_score": score,
            "passed": passed,
            "duplicate_case_ids": duplicate_case_ids,
            "duplicate_point_ids": duplicate_point_ids,
            "invalid_source_references": invalid_sources,
            "revision_instructions": instructions,
            "revision_count": revision_count,
            "scope": scope.model_dump(mode="json"),
            "out_of_scope": out_of_scope,
        }
    )
