from __future__ import annotations

import functools
import json
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Callable

from testing_workbench.artifact_tools import atomic_write_json, atomic_write_text, write_artifact
from testing_workbench.state import TestingState


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def initialize_run_files(state: TestingState) -> None:
    run_directory = Path(state["run_directory"])
    run_record = {
        "run_id": state["run_id"],
        "project_name": state["project_name"],
        "workspace_path": state["workspace_path"],
        "test_scope": state.get("test_scope", {}),
        "status": "running",
        "current_step": "initialize_run",
        "started_at": utc_now(),
        "finished_at": None,
        "revision_count": state.get("revision_count", 0),
        "generated_files": ["run.json", "trajectory.jsonl"],
    }
    atomic_write_json(run_directory / "run.json", run_record)
    atomic_write_text(run_directory / "trajectory.jsonl", "")
    append_event(run_directory, "initialize_run", "completed", 0, "Run initialized")


def append_event(
    run_directory: Path,
    node: str,
    status: str,
    duration_ms: int,
    summary: str,
) -> None:
    event = {
        "timestamp": utc_now(),
        "node": node,
        "status": status,
        "duration_ms": duration_ms,
        "output_summary": summary,
    }
    with (run_directory / "trajectory.jsonl").open("a", encoding="utf-8", newline="\n") as log:
        log.write(json.dumps(event, ensure_ascii=False) + "\n")
        log.flush()


def read_run(run_directory: Path) -> dict[str, Any]:
    with (run_directory / "run.json").open("r", encoding="utf-8") as run_file:
        return json.load(run_file)


def update_run(run_directory: Path, **updates: Any) -> None:
    record = read_run(run_directory)
    record.update(updates)
    atomic_write_json(run_directory / "run.json", record)


def _summary(node: str, result: dict[str, Any]) -> str:
    if node == "validate_workspace":
        return "Workspace validated"
    if node == "scan_project":
        count = result.get("project_scan", {}).get("file_count", 0)
        return f"Scanned {count} safe project files"
    if node == "build_project_context":
        count = result.get("project_context", {}).get("file_count", 0)
        return f"Built bounded context from {count} files"
    if node == "analyze_project":
        modules = len(result.get("project_summary", {}).get("business_modules", []))
        return f"Analyzed project with {modules} business modules"
    if node == "write_context_artifacts":
        return "Project manifest and bounded context written"
    if node == "write_summary_artifacts":
        return "Validated project summary artifacts written"
    if node == "design_tests":
        revision = result.get("revision_count", 0)
        count = len(result.get("test_cases", {}).get("test_cases", []))
        return f"Design round {revision}: generated {count} scoped test cases"
    if node == "review_tests":
        report = result.get("review_report", {})
        return (
            f"Review round {result.get('revision_count', 0)}: "
            f"score {report.get('coverage_score', 0)}, passed {report.get('passed', False)}"
        )
    if node == "prepare_revision":
        return f"Revision {result.get('revision_count', 0)} triggered"
    if node == "write_test_artifacts":
        return f"Final test assets written after {result.get('revision_count', 0)} revisions"
    if node == "generate_html_report":
        metrics = result.get("html_report", {})
        return (
            f"Generated {metrics.get('output_filename', 'test_cases.html')} with "
            f"{metrics.get('test_case_count', 0)} cases, "
            f"{metrics.get('test_point_count', 0)} points across "
            f"{metrics.get('module_count', 0)} modules"
        )
    if node == "finalize_run":
        return f"Run completed after {result.get('revision_count', 0)} revisions"
    return f"{node} completed"


def _safe_error(exc: Exception, state: TestingState) -> str:
    message = str(exc).replace(str(state.get("workspace_path", "")), "<workspace>")
    return message[:300] or type(exc).__name__


def _write_execution_summary(
    run_directory: Path,
    generated_files: list[str],
) -> None:
    events: list[dict[str, Any]] = []
    with (run_directory / "trajectory.jsonl").open("r", encoding="utf-8") as log:
        for line in log:
            if line.strip():
                events.append(json.loads(line))
    summary = {
        "status": "completed",
        "generated_files": generated_files,
        "steps": [
            {
                "node": event["node"],
                "status": event["status"],
                "duration_ms": event["duration_ms"],
                "summary": event["output_summary"],
            }
            for event in events
        ],
    }
    write_artifact(run_directory, "execution_summary.json", summary)


def track_step(node_name: str) -> Callable[[Callable[..., dict[str, Any]]], Callable[..., dict[str, Any]]]:
    def decorator(function: Callable[..., dict[str, Any]]) -> Callable[..., dict[str, Any]]:
        @functools.wraps(function)
        def wrapped(state: TestingState, *args: Any, **kwargs: Any) -> dict[str, Any]:
            run_directory = Path(state["run_directory"])
            started = time.perf_counter()
            update_run(run_directory, status="running", current_step=node_name)
            append_event(run_directory, node_name, "started", 0, f"{node_name} started")
            try:
                result = function(state, *args, **kwargs)
            except Exception as exc:
                duration = round((time.perf_counter() - started) * 1000)
                summary = _safe_error(exc, state)
                append_event(run_directory, node_name, "failed", duration, summary)
                update_run(
                    run_directory,
                    status="failed",
                    current_step=node_name,
                    failed_step=node_name,
                    error_type=type(exc).__name__,
                    error_summary=summary,
                    finished_at=utc_now(),
                )
                raise

            duration = round((time.perf_counter() - started) * 1000)
            append_event(run_directory, node_name, "completed", duration, _summary(node_name, result))
            generated = result.get("generated_files", state.get("generated_files", []))
            status = "completed" if node_name == "finalize_run" else "running"
            if node_name == "finalize_run":
                generated = list(
                    dict.fromkeys([*generated, "execution_summary.json"])
                )
                _write_execution_summary(run_directory, generated)
                result["generated_files"] = generated
            run_updates = {
                "status": status,
                "current_step": node_name,
                "generated_files": generated,
                "finished_at": utc_now() if status == "completed" else None,
            }
            if "revision_count" in result:
                run_updates["revision_count"] = result["revision_count"]
            if "review_report" in result:
                run_updates["coverage_score"] = result["review_report"].get(
                    "coverage_score"
                )
                run_updates["review_passed"] = result["review_report"].get("passed")
            update_run(
                run_directory,
                **run_updates,
            )
            return result

        return wrapped

    return decorator
