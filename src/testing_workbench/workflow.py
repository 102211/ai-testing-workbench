from __future__ import annotations

from datetime import datetime
from pathlib import Path
from uuid import uuid4

from langgraph.graph import END, START, StateGraph

from testing_workbench import __version__
from testing_workbench.artifact_tools import create_run_directory, write_artifact
from testing_workbench.analyzer import analyze_project
from testing_workbench.config import Settings
from testing_workbench.context_builder import build_project_context
from testing_workbench.html_renderer import render_test_cases_html
from testing_workbench.llm import LLMConfigurationError, TextLLM
from testing_workbench.scanner import scan_project
from testing_workbench.schemas import ProjectSummary
from testing_workbench.schemas import ReviewReport, TestCaseSet, TestPointSet, TestScope
from testing_workbench.security import (
    ensure_separate_roots,
    sanitize_project_name,
    validate_workspace_path,
)
from testing_workbench.state import TestingState
from testing_workbench.summary_renderer import render_project_summary_markdown
from testing_workbench.review_renderer import render_review_report_markdown
from testing_workbench.test_designer import design_tests
from testing_workbench.test_reviewer import review_tests
from testing_workbench.trajectory import initialize_run_files, read_run, track_step, utc_now
from testing_workbench.workspace_tools import WorkspaceTools


def _new_run_id() -> str:
    stamp = datetime.now().strftime("run_%Y%m%d_%H%M%S")
    return f"{stamp}_{uuid4().hex[:8]}"


def _test_scope(settings: Settings) -> TestScope:
    return TestScope.model_validate(settings.test_design.model_dump(mode="json"))


def initialize_run_node(state: TestingState) -> dict:
    initialize_run_files(state)
    return {
        "status": "running",
        "current_step": "initialize_run",
        "generated_files": ["run.json", "trajectory.jsonl"],
        "errors": [],
    }


@track_step("validate_workspace")
def validate_workspace_node(state: TestingState, settings: Settings) -> dict:
    workspace = validate_workspace_path(
        state["workspace_path"], settings.workspace.allowed_parent
    )
    ensure_separate_roots(workspace, settings.artifact_root, settings.project_root)
    return {
        "workspace_path": str(workspace),
        "project_name": sanitize_project_name(workspace.name),
        "status": "running",
        "current_step": "validate_workspace",
    }


@track_step("scan_project")
def scan_project_node(state: TestingState, settings: Settings) -> dict:
    tools = WorkspaceTools(
        Path(state["workspace_path"]),
        ignored_directories=settings.scanner.ignored_directories,
        denied_file_patterns=settings.scanner.denied_file_patterns,
        max_file_size_bytes=settings.workspace.max_file_size_kb * 1024,
    )
    scan = scan_project(tools)
    return {
        "project_scan": scan.model_dump(mode="json"),
        "status": "running",
        "current_step": "scan_project",
    }


@track_step("build_project_context")
def build_project_context_node(state: TestingState, settings: Settings) -> dict:
    tools = WorkspaceTools(
        Path(state["workspace_path"]),
        ignored_directories=settings.scanner.ignored_directories,
        denied_file_patterns=settings.scanner.denied_file_patterns,
        max_file_size_bytes=settings.workspace.max_file_size_kb * 1024,
    )
    context = build_project_context(
        state["project_scan"],
        tools,
        max_files=settings.context.max_files,
        max_chars_per_file=settings.context.max_chars_per_file,
        max_total_chars=settings.context.max_total_chars,
        layers=settings.test_design.layers,
    )
    return {
        "project_context": context.model_dump(mode="json"),
        "status": "running",
        "current_step": "build_project_context",
    }


@track_step("write_context_artifacts")
def write_context_artifacts_node(state: TestingState, settings: Settings) -> dict:
    del settings
    run_directory = Path(state["run_directory"])
    write_artifact(run_directory, "project_manifest.json", state["project_scan"])
    write_artifact(run_directory, "project_context.json", state["project_context"])
    generated = [
        *state.get("generated_files", []),
        "project_manifest.json",
        "project_context.json",
    ]
    return {
        "generated_files": generated,
        "status": "running",
        "current_step": "write_context_artifacts",
    }


@track_step("analyze_project")
def analyze_project_node(state: TestingState, llm: TextLLM | None) -> dict:
    if llm is None:
        raise LLMConfigurationError("an LLM client must be injected to analyze the project")
    summary = analyze_project(state["project_scan"], state["project_context"], llm)
    return {
        "project_summary": summary.model_dump(mode="json"),
        "status": "running",
        "current_step": "analyze_project",
    }


@track_step("write_summary_artifacts")
def write_summary_artifacts_node(state: TestingState, settings: Settings) -> dict:
    del settings
    run_directory = Path(state["run_directory"])
    write_artifact(run_directory, "project_summary.json", state["project_summary"])
    markdown = render_project_summary_markdown(
        ProjectSummary.model_validate(state["project_summary"])
    )
    write_artifact(run_directory, "project_summary.md", markdown)
    generated = [
        *state.get("generated_files", []),
        "project_summary.json",
        "project_summary.md",
    ]
    return {
        "generated_files": generated,
        "status": "running",
        "current_step": "write_summary_artifacts",
    }


@track_step("design_tests")
def design_tests_node(state: TestingState, llm: TextLLM | None) -> dict:
    if llm is None:
        raise LLMConfigurationError("an LLM client must be injected to design tests")
    revision_count = state.get("revision_count", 0)
    report = state.get("review_report", {})
    result = design_tests(
        state["project_scan"],
        state["project_context"],
        state["project_summary"],
        revision_count=revision_count,
        revision_instructions=report.get("revision_instructions", []),
        previous_test_points=state.get("test_points"),
        previous_test_cases=state.get("test_cases"),
        test_scope=state["test_scope"],
        llm=llm,
    )
    return {
        "test_points": TestPointSet(test_points=result.test_points).model_dump(mode="json"),
        "test_cases": TestCaseSet(test_cases=result.test_cases).model_dump(mode="json"),
        "revision_count": revision_count,
        "status": "running",
        "current_step": "design_tests",
    }


@track_step("review_tests")
def review_tests_node(
    state: TestingState,
    settings: Settings,
    llm: TextLLM | None,
) -> dict:
    if llm is None:
        raise LLMConfigurationError("an LLM client must be injected to review tests")
    report = review_tests(
        state["project_context"],
        state["project_summary"],
        state["test_points"],
        state["test_cases"],
        revision_count=state.get("revision_count", 0),
        passing_score=settings.review.passing_score,
        test_scope=state["test_scope"],
        llm=llm,
    )
    return {
        "review_report": report.model_dump(mode="json"),
        "revision_count": state.get("revision_count", 0),
        "status": "running",
        "current_step": "review_tests",
    }


@track_step("prepare_revision")
def prepare_revision_node(state: TestingState, settings: Settings) -> dict:
    revision_count = state.get("revision_count", 0) + 1
    if revision_count > settings.review.max_revisions:
        raise ValueError("revision_count exceeded configured maximum")
    return {
        "revision_count": revision_count,
        "status": "running",
        "current_step": "prepare_revision",
    }


def route_after_review(state: TestingState, settings: Settings) -> str:
    report = ReviewReport.model_validate(state["review_report"])
    if report.coverage_score >= settings.review.passing_score:
        return "finish"
    if state.get("revision_count", 0) < settings.review.max_revisions:
        return "revise"
    return "finish"


@track_step("write_test_artifacts")
def write_test_artifacts_node(state: TestingState, settings: Settings) -> dict:
    del settings
    run_directory = Path(state["run_directory"])
    points = TestPointSet.model_validate(state["test_points"])
    cases = TestCaseSet.model_validate(state["test_cases"])
    report = ReviewReport.model_validate(state["review_report"])
    write_artifact(run_directory, "test_points.json", points.model_dump(mode="json"))
    write_artifact(run_directory, "test_cases.json", cases.model_dump(mode="json"))
    write_artifact(run_directory, "review_report.json", report.model_dump(mode="json"))
    write_artifact(
        run_directory,
        "review_report.md",
        render_review_report_markdown(report),
    )
    generated = [
        *state.get("generated_files", []),
        "test_points.json",
        "test_cases.json",
        "review_report.json",
        "review_report.md",
    ]
    return {
        "generated_files": generated,
        "revision_count": state.get("revision_count", 0),
        "status": "running",
        "current_step": "write_test_artifacts",
    }


@track_step("generate_html_report")
def generate_html_report_node(state: TestingState, settings: Settings) -> dict:
    del settings
    run_directory = Path(state["run_directory"])
    summary = ProjectSummary.model_validate(state["project_summary"])
    points = TestPointSet.model_validate(state["test_points"])
    cases = TestCaseSet.model_validate(state["test_cases"])
    report = ReviewReport.model_validate(state["review_report"])
    scope = TestScope.model_validate(state["test_scope"])
    run_record = read_run(run_directory)
    modules = {
        item.module for item in [*points.test_points, *cases.test_cases]
    }
    html = render_test_cases_html(
        run_id=state["run_id"],
        project_name=state["project_name"],
        generated_at=utc_now(),
        run_status=str(run_record.get("status", state.get("status", "running"))),
        app_version=__version__,
        project_summary=summary,
        test_points=points,
        test_cases=cases,
        review_report=report,
        test_scope=scope,
        revision_count=state.get("revision_count", 0),
    )
    write_artifact(run_directory, "test_cases.html", html)
    generated = list(
        dict.fromkeys([*state.get("generated_files", []), "test_cases.html"])
    )
    return {
        "generated_files": generated,
        "html_report": {
            "test_case_count": len(cases.test_cases),
            "test_point_count": len(points.test_points),
            "module_count": len(modules),
            "output_filename": "test_cases.html",
        },
        "revision_count": state.get("revision_count", 0),
        "status": "running",
        "current_step": "generate_html_report",
    }


@track_step("finalize_run")
def finalize_run_node(state: TestingState, settings: Settings) -> dict:
    del settings
    return {
        "status": "completed",
        "current_step": "finalize_run",
        "generated_files": list(state.get("generated_files", [])),
        "revision_count": state.get("revision_count", 0),
    }


def build_workflow(settings: Settings, llm: TextLLM | None = None):
    graph = StateGraph(TestingState)
    graph.add_node("initialize_run", initialize_run_node)
    graph.add_node(
        "validate_workspace", lambda state: validate_workspace_node(state, settings)
    )
    graph.add_node("scan_project", lambda state: scan_project_node(state, settings))
    graph.add_node(
        "build_project_context",
        lambda state: build_project_context_node(state, settings),
    )
    graph.add_node("analyze_project", lambda state: analyze_project_node(state, llm))
    graph.add_node(
        "write_context_artifacts",
        lambda state: write_context_artifacts_node(state, settings),
    )
    graph.add_node(
        "write_summary_artifacts",
        lambda state: write_summary_artifacts_node(state, settings),
    )
    graph.add_node("design_tests", lambda state: design_tests_node(state, llm))
    graph.add_node(
        "review_tests", lambda state: review_tests_node(state, settings, llm)
    )
    graph.add_node(
        "prepare_revision", lambda state: prepare_revision_node(state, settings)
    )
    graph.add_node(
        "write_test_artifacts",
        lambda state: write_test_artifacts_node(state, settings),
    )
    graph.add_node(
        "generate_html_report",
        lambda state: generate_html_report_node(state, settings),
    )
    graph.add_node("finalize_run", lambda state: finalize_run_node(state, settings))
    graph.add_edge(START, "initialize_run")
    graph.add_edge("initialize_run", "validate_workspace")
    graph.add_edge("validate_workspace", "scan_project")
    graph.add_edge("scan_project", "build_project_context")
    graph.add_edge("build_project_context", "write_context_artifacts")
    graph.add_edge("write_context_artifacts", "analyze_project")
    graph.add_edge("analyze_project", "write_summary_artifacts")
    graph.add_edge("write_summary_artifacts", "design_tests")
    graph.add_edge("design_tests", "review_tests")
    graph.add_conditional_edges(
        "review_tests",
        lambda state: route_after_review(state, settings),
        {"revise": "prepare_revision", "finish": "write_test_artifacts"},
    )
    graph.add_edge("prepare_revision", "design_tests")
    graph.add_edge("write_test_artifacts", "generate_html_report")
    graph.add_edge("generate_html_report", "finalize_run")
    graph.add_edge("finalize_run", END)
    return graph.compile()


def run_workflow(
    settings: Settings,
    workspace: str | Path | None = None,
    *,
    llm: TextLLM | None = None,
    raise_on_error: bool = False,
) -> TestingState:
    raw_workspace = str(workspace or settings.default_workspace)
    raw_name = Path(raw_workspace.rstrip("/\\")).name or "project"
    project_name = sanitize_project_name(raw_name)
    run_id = _new_run_id()
    run_directory = create_run_directory(settings.artifact_root, project_name, run_id)
    initial_state: TestingState = {
        "run_id": run_id,
        "workspace_path": raw_workspace,
        "project_name": project_name,
        "run_directory": str(run_directory),
        "test_scope": _test_scope(settings).model_dump(mode="json"),
        "status": "pending",
        "current_step": "",
        "revision_count": 0,
        "generated_files": [],
        "errors": [],
    }
    try:
        return build_workflow(settings, llm).invoke(initial_state)
    except Exception as exc:
        if raise_on_error:
            raise
        record = read_run(run_directory)
        return {
            **initial_state,
            "status": "failed",
            "current_step": record.get("failed_step", record.get("current_step", "")),
            "generated_files": record.get("generated_files", []),
            "errors": [
                {
                    "type": record.get("error_type", type(exc).__name__),
                    "summary": record.get("error_summary", str(exc)[:300]),
                }
            ],
        }
