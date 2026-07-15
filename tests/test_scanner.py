from testing_workbench.scanner import scan_project
from testing_workbench.workspace_tools import WorkspaceTools


def test_scanner_reports_structure_not_business_modules(project_environment):
    settings, workspace, _, _ = project_environment
    tools = WorkspaceTools(
        workspace,
        ignored_directories=settings.scanner.ignored_directories,
        denied_file_patterns=settings.scanner.denied_file_patterns,
        max_file_size_bytes=settings.workspace.max_file_size_kb * 1024,
    )
    scan = scan_project(tools)
    data = scan.model_dump()

    assert {"backend", "frontend"}.issubset(set(scan.detected_directories))
    assert {"Express", "Sequelize", "React", "Vite"}.issubset(
        set(scan.detected_frameworks)
    )
    assert "backend/routes/users.js" in scan.route_files
    assert "backend/controllers/users.js" in scan.controller_files
    assert "backend/models/User.js" in scan.model_files
    assert "frontend/src/routes/Home.jsx" in scan.frontend_page_files
    assert "frontend/src/components/Nav.jsx" in scan.component_files
    assert "frontend/src/services/api.js" in scan.service_files
    assert "business_modules" not in data

