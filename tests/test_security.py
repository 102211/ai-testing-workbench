from __future__ import annotations

from pathlib import Path

import pytest

from testing_workbench.artifact_tools import create_run_directory, write_artifact
from testing_workbench.security import SensitiveFileError, WorkspaceSecurityError, validate_workspace_path
from testing_workbench.workspace_tools import WorkspaceReadError, WorkspaceTools


def make_tools(settings, workspace: Path) -> WorkspaceTools:
    return WorkspaceTools(
        workspace,
        ignored_directories=settings.scanner.ignored_directories,
        denied_file_patterns=settings.scanner.denied_file_patterns,
        max_file_size_bytes=settings.workspace.max_file_size_kb * 1024,
    )


def test_workspace_boundary_and_path_traversal(project_environment, tmp_path: Path):
    settings, workspace, allowed_parent, _ = project_environment
    assert validate_workspace_path(workspace, allowed_parent) == workspace.resolve()

    outside = tmp_path / "outside"
    outside.mkdir()
    with pytest.raises(WorkspaceSecurityError):
        validate_workspace_path(outside, allowed_parent)
    with pytest.raises(WorkspaceSecurityError):
        validate_workspace_path(f"{workspace}\\..\\realworld", allowed_parent)

    tools = make_tools(settings, workspace)
    with pytest.raises(WorkspaceSecurityError):
        tools.read_file(str((workspace / "package.json").resolve()))
    with pytest.raises(WorkspaceSecurityError):
        tools.read_file("../package.json")


def test_workspace_tools_enforce_policy(project_environment):
    settings, workspace, _, _ = project_environment
    tools = make_tools(settings, workspace)
    files = tools.list_files()
    assert "package.json" in files
    assert ".env" not in files
    assert not any("node_modules" in path for path in files)
    assert "vitest" in tools.read_file("package.json")
    assert tools.search_code("router.post")[0]["path"] == "backend/routes/users.js"

    with pytest.raises(SensitiveFileError):
        tools.read_file(".env")
    large = workspace / "large.txt"
    large.write_text("x" * (50 * 1024 + 1), encoding="utf-8")
    with pytest.raises(WorkspaceReadError):
        tools.read_file("large.txt")


def test_artifacts_stay_in_run_directory(project_environment):
    settings, workspace, _, _ = project_environment
    run_directory = create_run_directory(settings.artifact_root, "realworld", "run_test")
    result = write_artifact(run_directory, "result.json", {"ok": True})
    assert result.is_file()
    assert workspace not in result.parents
    with pytest.raises(WorkspaceSecurityError):
        write_artifact(run_directory, "../escape.json", {})

