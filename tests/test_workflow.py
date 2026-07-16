from __future__ import annotations

import json
from pathlib import Path

from testing_workbench.llm import FakeLLM, LLMTimeoutError
from testing_workbench.workflow import run_workflow


def snapshot_files(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file()
    }


def test_minimal_workflow_completes_without_modifying_workspace(
    project_environment,
    valid_summary_payload,
    valid_design_payload,
    passing_review_payload,
):
    settings, workspace, _, _ = project_environment
    before = snapshot_files(workspace)
    llm = FakeLLM(
        [
            json.dumps(valid_summary_payload),
            json.dumps(valid_design_payload),
            json.dumps(passing_review_payload),
        ]
    )
    state = run_workflow(settings, workspace, llm=llm)
    after = snapshot_files(workspace)

    assert state["status"] == "completed"
    assert before == after
    run_directory = Path(state["run_directory"])
    assert (run_directory / "run.json").is_file()
    assert (run_directory / "trajectory.jsonl").is_file()
    assert (run_directory / "project_manifest.json").is_file()
    assert (run_directory / "project_context.json").is_file()
    assert (run_directory / "project_summary.json").is_file()
    assert (run_directory / "project_summary.md").is_file()
    assert (run_directory / "test_points.json").is_file()
    assert (run_directory / "test_cases.json").is_file()
    assert (run_directory / "review_report.json").is_file()
    assert (run_directory / "review_report.md").is_file()
    assert (run_directory / "execution_summary.json").is_file()
    record = json.loads((run_directory / "run.json").read_text(encoding="utf-8"))
    assert record["status"] == "completed"
    assert state["revision_count"] == 0
    assert len(llm.calls) == 3


def test_failed_validation_keeps_run_record(project_environment, tmp_path: Path):
    settings, _, _, _ = project_environment
    outside = tmp_path / "outside-project"
    outside.mkdir()
    state = run_workflow(settings, outside)

    assert state["status"] == "failed"
    run_directory = Path(state["run_directory"])
    record = json.loads((run_directory / "run.json").read_text(encoding="utf-8"))
    assert record["status"] == "failed"
    assert record["failed_step"] == "validate_workspace"
    assert (run_directory / "trajectory.jsonl").stat().st_size > 0


def test_analyzer_failure_keeps_manifest_and_context(project_environment):
    settings, workspace, _, _ = project_environment

    class TimeoutLLM:
        def complete(self, *args, **kwargs):
            raise LLMTimeoutError("LLM request timed out after 180 seconds")

    state = run_workflow(settings, workspace, llm=TimeoutLLM())
    run_directory = Path(state["run_directory"])

    assert state["status"] == "failed"
    assert state["current_step"] == "analyze_project"
    assert (run_directory / "project_manifest.json").is_file()
    assert (run_directory / "project_context.json").is_file()
    assert not (run_directory / "project_summary.json").exists()
    assert "project_manifest.json" in state["generated_files"]
    assert "project_context.json" in state["generated_files"]
