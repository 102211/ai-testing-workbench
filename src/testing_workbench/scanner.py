from __future__ import annotations

import json
from pathlib import PurePosixPath
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from testing_workbench.workspace_tools import WorkspaceReadError, WorkspaceTools


LANGUAGES = {
    ".py": "Python",
    ".js": "JavaScript",
    ".jsx": "JavaScript/JSX",
    ".ts": "TypeScript",
    ".tsx": "TypeScript/TSX",
    ".json": "JSON",
    ".yaml": "YAML",
    ".yml": "YAML",
    ".md": "Markdown",
    ".html": "HTML",
    ".css": "CSS",
}

FRAMEWORK_DEPENDENCIES = {
    "react": "React",
    "vite": "Vite",
    "express": "Express",
    "sequelize": "Sequelize",
    "langgraph": "LangGraph",
    "fastapi": "FastAPI",
}


class ProjectScan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_name: str
    file_count: int = Field(ge=0)
    detected_directories: list[str]
    detected_languages: list[str]
    detected_frameworks: list[str]
    manifests: list[str]
    package_scripts: dict[str, dict[str, str]]
    entry_points: list[str]
    route_files: list[str]
    controller_files: list[str]
    model_files: list[str]
    migration_files: list[str]
    frontend_page_files: list[str]
    component_files: list[str]
    service_files: list[str]
    test_files: list[str]
    warnings: list[str]


def _under(path: PurePosixPath, directory: str) -> bool:
    return directory.casefold() in {part.casefold() for part in path.parts[:-1]}


def _is_test_file(path: PurePosixPath) -> bool:
    name = path.name.casefold()
    return (
        ".test." in name
        or ".spec." in name
        or name.startswith("test_")
        or _under(path, "tests")
        or _under(path, "__tests__")
    )


def scan_project(tools: WorkspaceTools) -> ProjectScan:
    files = tools.list_files()
    paths = [PurePosixPath(path) for path in files]
    directories = sorted(
        {
            PurePosixPath(*path.parts[:depth]).as_posix()
            for path in paths
            for depth in range(1, len(path.parts))
        },
        key=str.casefold,
    )
    languages = sorted(
        {LANGUAGES[path.suffix.casefold()] for path in paths if path.suffix.casefold() in LANGUAGES}
    )
    manifests = sorted(
        [path.as_posix() for path in paths if path.name in {"package.json", "pyproject.toml", "requirements.txt"}],
        key=str.casefold,
    )

    frameworks: set[str] = set()
    package_scripts: dict[str, dict[str, str]] = {}
    warnings: list[str] = []
    for manifest in manifests:
        if not manifest.endswith("package.json"):
            continue
        try:
            package = json.loads(tools.read_file(manifest))
        except (json.JSONDecodeError, WorkspaceReadError) as exc:
            warnings.append(f"Could not parse {manifest}: {type(exc).__name__}")
            continue
        dependencies: dict[str, Any] = {}
        dependencies.update(package.get("dependencies") or {})
        dependencies.update(package.get("devDependencies") or {})
        for dependency, framework in FRAMEWORK_DEPENDENCIES.items():
            if dependency in dependencies:
                frameworks.add(framework)
        scripts = package.get("scripts") or {}
        if isinstance(scripts, dict):
            package_scripts[manifest] = {
                str(name): str(command) for name, command in scripts.items()
            }

    def select(predicate: Any) -> list[str]:
        return sorted(
            [path.as_posix() for path in paths if predicate(path)], key=str.casefold
        )

    entry_names = {"main.py", "app.py", "server.py", "index.js", "main.js", "main.jsx", "main.ts", "main.tsx"}
    return ProjectScan(
        project_name=tools.workspace_root.name,
        file_count=len(files),
        detected_directories=directories,
        detected_languages=languages,
        detected_frameworks=sorted(frameworks),
        manifests=manifests,
        package_scripts=package_scripts,
        entry_points=select(lambda path: path.name.casefold() in entry_names and len(path.parts) <= 4),
        route_files=select(
            lambda path: _under(path, "routes")
            and "backend" in {part.casefold() for part in path.parts}
        ),
        controller_files=select(lambda path: _under(path, "controllers")),
        model_files=select(lambda path: _under(path, "models")),
        migration_files=select(lambda path: _under(path, "migrations")),
        frontend_page_files=select(
            lambda path: "frontend" in {part.casefold() for part in path.parts}
            and (_under(path, "routes") or _under(path, "pages"))
        ),
        component_files=select(lambda path: _under(path, "components")),
        service_files=select(lambda path: _under(path, "services")),
        test_files=select(_is_test_file),
        warnings=warnings,
    )
