from __future__ import annotations

import json

from testing_workbench.context_builder import build_project_context
from testing_workbench.llm import FakeLLM
from testing_workbench.review_renderer import render_review_report_markdown
from testing_workbench.scanner import scan_project
from testing_workbench.schemas import (
    ProjectSummary,
    ReviewReport,
    TestCaseSet as CaseSet,
    TestDesignResult as DesignResult,
    TestPointSet as PointSet,
)
from testing_workbench.test_designer import design_tests
from testing_workbench.test_reviewer import review_tests
from testing_workbench.workspace_tools import WorkspaceTools


def build_inputs(settings, workspace, summary_payload):
    tools = WorkspaceTools(
        workspace,
        ignored_directories=settings.scanner.ignored_directories,
        denied_file_patterns=settings.scanner.denied_file_patterns,
        max_file_size_bytes=settings.workspace.max_file_size_kb * 1024,
    )
    manifest = scan_project(tools)
    context = build_project_context(manifest, tools)
    summary = ProjectSummary.model_validate(summary_payload)
    return manifest, context, summary


def test_designer_generates_valid_points_cases_and_sources(
    project_environment,
    valid_summary_payload,
    valid_design_payload,
):
    settings, workspace, _, _ = project_environment
    manifest, context, summary = build_inputs(settings, workspace, valid_summary_payload)
    llm = FakeLLM(json.dumps(valid_design_payload))

    result = design_tests(
        manifest.model_dump(mode="json"),
        context,
        summary,
        revision_count=0,
        revision_instructions=[],
        previous_test_points=None,
        previous_test_cases=None,
        test_scope=settings.test_design.model_dump(mode="json"),
        llm=llm,
    )

    assert isinstance(result, DesignResult)
    assert result.test_points[0].point_id == "TP-LOGIN-001"
    assert result.test_cases[0].case_id == "TC-LOGIN-001"
    assert result.test_cases[0].source_references[0].path in {
        item.path for item in context.files
    }


def test_designer_revision_receives_instructions_and_previous_assets(
    project_environment,
    valid_summary_payload,
    valid_design_payload,
):
    settings, workspace, _, _ = project_environment
    manifest, context, summary = build_inputs(settings, workspace, valid_summary_payload)
    llm = FakeLLM(json.dumps(valid_design_payload))
    points = PointSet(test_points=valid_design_payload["test_points"])
    cases = CaseSet(test_cases=valid_design_payload["test_cases"])

    design_tests(
        manifest.model_dump(mode="json"),
        context,
        summary,
        revision_count=1,
        revision_instructions=["补充异常登录场景"],
        previous_test_points=points,
        previous_test_cases=cases,
        test_scope=settings.test_design.model_dump(mode="json"),
        llm=llm,
    )

    prompt = llm.calls[0]["prompt"]
    assert "补充异常登录场景" in prompt
    assert "TC-LOGIN-001" in prompt
    assert '"revision_count":1' in prompt


def test_designer_enforces_frontend_functional_scope_and_output_budget(
    project_environment,
    valid_summary_payload,
    valid_design_payload,
):
    settings, workspace, _, _ = project_environment
    manifest, context, summary = build_inputs(settings, workspace, valid_summary_payload)
    design = json.loads(json.dumps(valid_design_payload))
    design["test_cases"][0]["test_type"] = "functional"
    extra_case = json.loads(json.dumps(design["test_cases"][0]))
    extra_case["case_id"] = "TC-LOGIN-002"
    extra_case["test_type"] = "api"
    design["test_cases"].append(extra_case)
    llm = FakeLLM(json.dumps(design))
    scope = {
        "scope_name": "frontend-functional-mvp",
        "layers": ["frontend"],
        "test_types": ["functional"],
        "max_modules": 3,
        "max_test_points": 8,
        "max_test_cases": 1,
        "max_steps_per_case": 1,
        "max_output_tokens": 1024,
    }

    result = design_tests(
        manifest.model_dump(mode="json"),
        context,
        summary,
        revision_count=0,
        revision_instructions=[],
        previous_test_points=None,
        previous_test_cases=None,
        test_scope=scope,
        llm=llm,
    )

    assert len(result.test_cases) == 1
    assert result.test_cases[0].test_type == "functional"
    assert len(result.test_cases[0].steps) == 1
    assert llm.calls[0]["max_tokens"] == 1024


def test_reviewer_detects_missing_modules_duplicate_ids_and_invalid_sources(
    project_environment,
    valid_summary_payload,
    valid_design_payload,
    passing_review_payload,
):
    settings, workspace, _, _ = project_environment
    _, context, summary = build_inputs(settings, workspace, valid_summary_payload)
    design = json.loads(json.dumps(valid_design_payload))
    duplicate = json.loads(json.dumps(design["test_cases"][0]))
    duplicate["source_references"][0]["path"] = "outside/context.js"
    design["test_cases"].append(duplicate)
    review_payload = {
        **passing_review_payload,
        "missing_modules": ["Profile"],
        "missing_scenarios": ["Invalid password"],
    }

    report = review_tests(
        context,
        summary,
        PointSet(test_points=design["test_points"]),
        CaseSet(test_cases=design["test_cases"]),
        revision_count=0,
        passing_score=85,
        test_scope=settings.test_design.model_dump(mode="json"),
        llm=FakeLLM(json.dumps(review_payload)),
    )

    assert isinstance(report, ReviewReport)
    assert report.missing_modules == ["Profile"]
    assert report.duplicate_case_ids == ["TC-LOGIN-001"]
    assert report.invalid_source_references[0].path == "outside/context.js"
    assert report.coverage_score == 84
    assert report.passed is False
    assert report.scope is not None
    assert report.scope.scope_name == settings.test_design.scope_name


def test_review_markdown_contains_required_fields(passing_review_payload):
    report = ReviewReport.model_validate(
        {**passing_review_payload, "revision_count": 2}
    )

    markdown = render_review_report_markdown(report)

    assert "Coverage Score" in markdown
    assert "Passed" in markdown
    assert "Missing Modules" in markdown
    assert "Missing Scenarios" in markdown
    assert "Invalid Source References" in markdown
    assert "Revision Instructions" in markdown
    assert "Revision Count：**2**" in markdown
