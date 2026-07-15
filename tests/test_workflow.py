from __future__ import annotations

import json
from pathlib import Path

from testing_workbench.workflow import run_workflow


def snapshot_files(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file()
    }


def test_minimal_workflow_completes_without_modifying_workspace(project_environment):
    settings, workspace, _, _ = project_environment
    before = snapshot_files(workspace)
    state = run_workflow(settings, workspace)
    after = snapshot_files(workspace)

    assert state["status"] == "completed"
    assert before == after
    run_directory = Path(state["run_directory"])
    assert (run_directory / "run.json").is_file()
    assert (run_directory / "trajectory.jsonl").is_file()
    assert (run_directory / "project_manifest.json").is_file()
    assert (run_directory / "execution_summary.json").is_file()
    record = json.loads((run_directory / "run.json").read_text(encoding="utf-8"))
    assert record["status"] == "completed"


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

