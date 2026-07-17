from __future__ import annotations

from testing_workbench.context_builder import build_project_context
from testing_workbench.scanner import scan_project
from testing_workbench.workspace_tools import WorkspaceTools


def make_tools(settings, workspace):
    return WorkspaceTools(
        workspace,
        ignored_directories=settings.scanner.ignored_directories,
        denied_file_patterns=settings.scanner.denied_file_patterns,
        max_file_size_bytes=settings.workspace.max_file_size_kb * 1024,
    )


def test_context_builder_selects_key_files_and_skips_sensitive(project_environment):
    settings, workspace, _, _ = project_environment
    tools = make_tools(settings, workspace)
    context = build_project_context(scan_project(tools), tools)
    paths = [item.path for item in context.files]

    assert paths[:4] == [
        "README.md",
        "package.json",
        "backend/package.json",
        "frontend/package.json",
    ]
    assert "backend/routes/users.js" in paths
    assert ".env" not in paths
    assert "SECRET=hidden" not in "".join(item.content for item in context.files)


def test_context_builder_obeys_file_and_character_limits(project_environment):
    settings, workspace, _, _ = project_environment
    (workspace / "README.md").write_text("r" * 100, encoding="utf-8")
    tools = make_tools(settings, workspace)
    scan = scan_project(tools)

    per_file = build_project_context(
        scan,
        tools,
        max_files=30,
        max_chars_per_file=12,
        max_total_chars=80_000,
    )
    assert all(item.included_characters <= 12 for item in per_file.files)
    readme = next(item for item in per_file.files if item.path == "README.md")
    assert readme.original_characters == 100
    assert readme.included_characters == 12

    total = build_project_context(
        scan,
        tools,
        max_files=30,
        max_chars_per_file=20,
        max_total_chars=25,
    )
    assert total.total_included_characters == 25
    assert sum(item.included_characters for item in total.files) == 25

    count = build_project_context(
        scan,
        tools,
        max_files=3,
        max_chars_per_file=8_000,
        max_total_chars=80_000,
    )
    assert count.file_count == 3

    hard_caps = build_project_context(
        scan,
        tools,
        max_files=300,
        max_chars_per_file=80_000,
        max_total_chars=800_000,
    )
    assert hard_caps.limits == {
        "max_files": 30,
        "max_chars_per_file": 8_000,
        "max_total_chars": 80_000,
    }


def test_context_builder_keeps_frontend_and_backend_coverage(project_environment):
    settings, workspace, _, _ = project_environment
    for index in range(30):
        (workspace / "backend" / "routes" / f"route_{index:02}.js").write_text(
            "router.get('/')\n",
            encoding="utf-8",
        )
    tools = make_tools(settings, workspace)

    context = build_project_context(scan_project(tools), tools, max_files=20)
    paths = {item.path for item in context.files}

    assert "backend/routes/route_00.js" in paths
    assert "frontend/src/routes/Home.jsx" in paths
    assert "frontend/src/components/Nav.jsx" in paths
    assert "frontend/src/services/api.js" in paths


def test_context_builder_can_limit_evidence_to_frontend(project_environment):
    settings, workspace, _, _ = project_environment
    tools = make_tools(settings, workspace)

    context = build_project_context(
        scan_project(tools),
        tools,
        max_files=12,
        max_chars_per_file=4_000,
        max_total_chars=20_000,
        layers=["frontend"],
    )
    paths = {item.path for item in context.files}

    assert "frontend/package.json" in paths
    assert "frontend/src/routes/Home.jsx" in paths
    assert "frontend/src/components/Nav.jsx" in paths
    assert not any(path.startswith("backend/") for path in paths)
