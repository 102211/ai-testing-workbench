from typing import Any, TypedDict


class TestingState(TypedDict, total=False):
    """Small, serializable state shared by the deterministic workflow."""

    run_id: str
    workspace_path: str
    project_name: str
    run_directory: str

    status: str
    current_step: str

    project_scan: dict[str, Any]
    project_context: dict[str, Any]
    project_summary: dict[str, Any]
    test_points: dict[str, Any]
    test_cases: dict[str, Any]
    review_report: dict[str, Any]
    test_scope: dict[str, Any]
    html_report: dict[str, Any]
    revision_count: int
    generated_files: list[str]
    errors: list[dict[str, Any]]
