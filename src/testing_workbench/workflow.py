from __future__ import annotations

from datetime import datetime
from pathlib import Path
from uuid import uuid4

from langgraph.graph import END, START, StateGraph

from testing_workbench.artifact_tools import create_run_directory, write_artifact
from testing_workbench.analyzer import analyze_project
from testing_workbench.config import Settings
from testing_workbench.context_builder import build_project_context
from testing_workbench.llm import LLMConfigurationError, TextLLM
from testing_workbench.scanner import scan_project
from testing_workbench.schemas import ProjectSummary
from testing_workbench.security import (
    ensure_separate_roots,
    sanitize_project_name,
    validate_workspace_path,
)
from testing_workbench.state import TestingState
from testing_workbench.summary_renderer import render_project_summary_markdown
from testing_workbench.trajectory import initialize_run_files, read_run, track_step
from testing_workbench.workspace_tools import WorkspaceTools


def _new_run_id() -> str:
    stamp = datetime.now().strftime("run_%Y%m%d_%H%M%S")
    return f"{stamp}_{uuid4().hex[:8]}"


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


@track_step("finalize_run")
def finalize_run_node(state: TestingState, settings: Settings) -> dict:
    del settings
    return {
        "status": "completed",
        "current_step": "finalize_run",
        "generated_files": list(state.get("generated_files", [])),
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
    graph.add_node("finalize_run", lambda state: finalize_run_node(state, settings))
    graph.add_edge(START, "initialize_run")
    graph.add_edge("initialize_run", "validate_workspace")
    graph.add_edge("validate_workspace", "scan_project")
    graph.add_edge("scan_project", "build_project_context")
    graph.add_edge("build_project_context", "write_context_artifacts")
    graph.add_edge("write_context_artifacts", "analyze_project")
    graph.add_edge("analyze_project", "write_summary_artifacts")
    graph.add_edge("write_summary_artifacts", "finalize_run")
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
        "status": "pending",
        "current_step": "",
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
