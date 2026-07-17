from __future__ import annotations

import json
from pathlib import Path

from testing_workbench.llm import FakeLLM
from testing_workbench.schemas import (
    ReviewReport,
    TestCaseSet as CaseSet,
    TestPointSet as PointSet,
)
from testing_workbench.workflow import run_workflow


def failed_review(score: int, instruction: str, revision_count: int) -> dict:
    return {
        "coverage_score": score,
        "passed": False,
        "missing_modules": ["Missing module"],
        "missing_scenarios": ["Missing scenario"],
        "duplicate_case_ids": [],
        "duplicate_point_ids": [],
        "duplicate_cases": [],
        "invalid_source_references": [],
        "revision_instructions": [instruction],
        "revision_count": revision_count,
    }


def test_review_loop_stops_after_reaching_passing_score(
    project_environment,
    valid_summary_payload,
    valid_design_payload,
    passing_review_payload,
):
    settings, workspace, _, _ = project_environment
    instruction = "补充异常场景"
    llm = FakeLLM(
        [
            json.dumps(valid_summary_payload),
            json.dumps(valid_design_payload),
            json.dumps(failed_review(70, instruction, 0)),
            json.dumps(valid_design_payload),
            json.dumps({**passing_review_payload, "coverage_score": 85}),
        ]
    )

    state = run_workflow(settings, workspace, llm=llm)

    assert state["status"] == "completed"
    assert state["revision_count"] == 1
    assert state["review_report"]["passed"] is True
    assert state["review_report"]["coverage_score"] == 85
    assert len(llm.calls) == 5
    assert instruction in llm.calls[3]["prompt"]
    assert "TC-LOGIN-001" in llm.calls[3]["prompt"]


def test_review_loop_never_exceeds_two_revisions_and_saves_failure(
    project_environment,
    valid_summary_payload,
    valid_design_payload,
):
    settings, workspace, _, _ = project_environment
    llm = FakeLLM(
        [
            json.dumps(valid_summary_payload),
            json.dumps(valid_design_payload),
            json.dumps(failed_review(60, "revision zero", 0)),
            json.dumps(valid_design_payload),
            json.dumps(failed_review(70, "revision one", 1)),
            json.dumps(valid_design_payload),
            json.dumps(failed_review(80, "revision two", 2)),
        ]
    )

    state = run_workflow(settings, workspace, llm=llm)
    run_directory = Path(state["run_directory"])
    report = ReviewReport.model_validate_json(
        (run_directory / "review_report.json").read_text(encoding="utf-8")
    )
    points = PointSet.model_validate_json(
        (run_directory / "test_points.json").read_text(encoding="utf-8")
    )
    cases = CaseSet.model_validate_json(
        (run_directory / "test_cases.json").read_text(encoding="utf-8")
    )
    trajectory = [
        json.loads(line)
        for line in (run_directory / "trajectory.jsonl").read_text(encoding="utf-8").splitlines()
        if line
    ]
    trajectory_text = json.dumps(trajectory, ensure_ascii=False)

    assert state["status"] == "completed"
    assert state["revision_count"] == 2
    assert report.passed is False
    assert report.coverage_score == 80
    assert points.test_points and cases.test_cases
    assert len(llm.calls) == 7
    assert sum(
        event["node"] == "design_tests" and event["status"] == "completed"
        for event in trajectory
    ) == 3
    assert sum(
        event["node"] == "review_tests" and event["status"] == "completed"
        for event in trajectory
    ) == 3
    assert sum(
        event["node"] == "prepare_revision" and event["status"] == "completed"
        for event in trajectory
    ) == 2
    assert "Revision 3 triggered" not in trajectory_text
    assert "previous_test_cases" not in trajectory_text
    assert "router.post" not in trajectory_text
