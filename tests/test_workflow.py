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
    assert (run_directory / "test_cases.html").is_file()
    assert (run_directory / "execution_summary.json").is_file()
    record = json.loads((run_directory / "run.json").read_text(encoding="utf-8"))
    execution = json.loads(
        (run_directory / "execution_summary.json").read_text(encoding="utf-8")
    )
    actual_files = sorted(path.name for path in run_directory.iterdir() if path.is_file())
    assert record["status"] == "completed"
    assert "test_cases.html" in record["generated_files"]
    assert sorted(record["generated_files"]) == actual_files
    assert execution["generated_files"] == record["generated_files"]
    assert any(
        step["node"] == "generate_html_report" and step["status"] == "completed"
        for step in execution["steps"]
    )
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


def test_html_failure_is_recorded_without_listing_missing_file(
    project_environment,
    valid_summary_payload,
    valid_design_payload,
    passing_review_payload,
    monkeypatch,
):
    settings, workspace, _, _ = project_environment
    llm = FakeLLM(
        [
            json.dumps(valid_summary_payload),
            json.dumps(valid_design_payload),
            json.dumps(passing_review_payload),
        ]
    )

    def fail_renderer(**kwargs):
        del kwargs
        raise ValueError("HTML rendering failed safely")

    monkeypatch.setattr(
        "testing_workbench.workflow.render_test_cases_html",
        fail_renderer,
    )
    state = run_workflow(settings, workspace, llm=llm)
    run_directory = Path(state["run_directory"])
    record = json.loads((run_directory / "run.json").read_text(encoding="utf-8"))
    trajectory = (run_directory / "trajectory.jsonl").read_text(encoding="utf-8")

    assert state["status"] == "failed"
    assert state["current_step"] == "generate_html_report"
    assert record["failed_step"] == "generate_html_report"
    assert "test_cases.html" not in record["generated_files"]
    assert not (run_directory / "test_cases.html").exists()
    assert '"node": "generate_html_report"' in trajectory
    assert '"status": "failed"' in trajectory


def test_run_artifacts_do_not_contain_api_key(
    project_environment,
    valid_summary_payload,
    valid_design_payload,
    passing_review_payload,
):
    settings, workspace, _, _ = project_environment
    secret = "sk-must-not-appear-in-artifacts"
    settings.model.api_key = secret
    llm = FakeLLM(
        [
            json.dumps(valid_summary_payload),
            json.dumps(valid_design_payload),
            json.dumps(passing_review_payload),
        ]
    )

    state = run_workflow(settings, workspace, llm=llm)
    run_directory = Path(state["run_directory"])
    artifact_text = "\n".join(
        path.read_text(encoding="utf-8")
        for path in run_directory.iterdir()
        if path.is_file()
    )

    assert state["status"] == "completed"
    assert secret not in artifact_text
