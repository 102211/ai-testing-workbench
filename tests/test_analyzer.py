from __future__ import annotations

import json

import pytest

from testing_workbench.analyzer import (
    SourceReferenceError,
    analyze_project,
    validate_source_references,
)
from testing_workbench.context_builder import build_project_context
from testing_workbench.llm import FakeLLM
from testing_workbench.scanner import scan_project
from testing_workbench.schemas import ProjectSummary
from testing_workbench.summary_renderer import render_project_summary_markdown
from testing_workbench.workspace_tools import WorkspaceTools


def build_fixture_context(settings, workspace):
    tools = WorkspaceTools(
        workspace,
        ignored_directories=settings.scanner.ignored_directories,
        denied_file_patterns=settings.scanner.denied_file_patterns,
        max_file_size_bytes=settings.workspace.max_file_size_kb * 1024,
    )
    scan = scan_project(tools)
    return scan, build_project_context(scan, tools)


def test_project_analyzer_validates_summary_and_uses_mock_llm(
    project_environment,
    valid_summary_payload,
):
    settings, workspace, _, _ = project_environment
    scan, context = build_fixture_context(settings, workspace)
    llm = FakeLLM(json.dumps(valid_summary_payload))

    summary = analyze_project(scan.model_dump(mode="json"), context, llm)

    assert isinstance(summary, ProjectSummary)
    assert summary.business_modules[0].name == "User login"
    assert len(llm.calls) == 1
    assert "project_context" in llm.calls[0]["prompt"]


def test_project_analyzer_hides_manifest_paths_outside_context(
    project_environment,
    valid_summary_payload,
):
    settings, workspace, _, _ = project_environment
    scan, context = build_fixture_context(settings, workspace)
    manifest = scan.model_dump(mode="json")
    hidden_path = "frontend/src/components/NotSelected.jsx"
    manifest["component_files"].append(hidden_path)
    llm = FakeLLM(json.dumps(valid_summary_payload))

    analyze_project(manifest, context, llm)

    prompt = llm.calls[0]["prompt"]
    assert hidden_path not in prompt
    assert '"allowed_source_paths"' in prompt


def test_project_analyzer_rejects_reference_outside_context(
    project_environment,
    valid_summary_payload,
):
    settings, workspace, _, _ = project_environment
    scan, context = build_fixture_context(settings, workspace)
    invalid = json.loads(json.dumps(valid_summary_payload))
    invalid["source_references"][0]["path"] = "backend/routes/not-present.js"

    with pytest.raises(SourceReferenceError, match="absent from project context"):
        analyze_project(
            scan.model_dump(mode="json"),
            context,
            FakeLLM(json.dumps(invalid)),
        )


def test_source_validation_checks_nested_references_and_markdown_renders(
    project_environment,
    valid_summary_payload,
):
    settings, workspace, _, _ = project_environment
    _, context = build_fixture_context(settings, workspace)
    summary = ProjectSummary.model_validate(valid_summary_payload)
    validate_source_references(summary, context)

    markdown = render_project_summary_markdown(summary)

    assert markdown.startswith("# realworld 项目摘要")
    assert "## API 接口" in markdown
    assert "POST /login" in markdown
    assert "backend/routes/users.js" in markdown

    invalid = summary.model_copy(deep=True)
    invalid.business_modules[0].source_references[0].path = "outside.js"
    with pytest.raises(SourceReferenceError):
        validate_source_references(invalid, context)
