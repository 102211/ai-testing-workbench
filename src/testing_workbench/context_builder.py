from __future__ import annotations

from collections.abc import Iterable
from pathlib import PurePosixPath

from testing_workbench.scanner import ProjectScan
from testing_workbench.schemas import ContextFile, ProjectContext
from testing_workbench.workspace_tools import WorkspaceReadError, WorkspaceTools


MAX_CONTEXT_FILES = 30
MAX_CHARS_PER_FILE = 8_000
MAX_TOTAL_CHARS = 80_000


def _sorted_unique(paths: Iterable[str]) -> list[str]:
    return sorted(set(paths), key=str.casefold)


def _frontend_route_configs(files: list[str]) -> list[str]:
    candidates: list[str] = []
    for value in files:
        path = PurePosixPath(value)
        folded_parts = {part.casefold() for part in path.parts}
        folded_name = path.name.casefold()
        if "frontend" not in folded_parts:
            continue
        if (
            "routes" in folded_parts
            or "router" in folded_name
            or folded_name.startswith("routes.")
            or folded_name.startswith("app.")
        ):
            candidates.append(value)
    return _sorted_unique(candidates)


def _candidate_groups(scan: ProjectScan, safe_files: list[str]) -> list[tuple[list[str], str]]:
    safe_lookup = {path.casefold(): path for path in safe_files}

    def exact(path: str) -> list[str]:
        match = safe_lookup.get(path.casefold())
        return [match] if match else []

    readmes = [
        path
        for path in safe_files
        if "/" not in path and PurePosixPath(path).name.casefold() == "readme.md"
    ]
    return [
        (_sorted_unique(readmes), "项目根目录说明文档"),
        (exact("package.json"), "项目根目录依赖与脚本清单"),
        (exact("backend/package.json"), "后端依赖与脚本清单"),
        (exact("frontend/package.json"), "前端依赖与脚本清单"),
        (_sorted_unique(scan.route_files), "后端路由定义"),
        (_sorted_unique(scan.controller_files), "后端控制器实现"),
        (_sorted_unique(scan.model_files), "后端数据模型定义"),
        (_sorted_unique(scan.migration_files), "后端数据库迁移定义"),
        (_sorted_unique(scan.frontend_page_files), "前端页面实现"),
        (_sorted_unique(scan.component_files), "前端组件实现"),
        (_sorted_unique(scan.service_files), "前端服务与接口调用"),
        (_frontend_route_configs(safe_files), "前端路由配置"),
    ]


def _prioritized_candidates(
    groups: list[tuple[list[str], str]],
) -> list[tuple[str, str]]:
    """Reserve broad category coverage, then fill remaining slots by priority."""

    planned: list[tuple[str, str]] = []
    seen: set[str] = set()
    coverage_per_group = 2
    for candidates, reason in groups:
        added = 0
        for path in candidates:
            if path in seen:
                continue
            planned.append((path, reason))
            seen.add(path)
            added += 1
            if added >= coverage_per_group:
                break
    for candidates, reason in groups:
        for path in candidates:
            if path not in seen:
                planned.append((path, reason))
                seen.add(path)
    return planned


def _filter_groups_by_layers(
    groups: list[tuple[list[str], str]],
    layers: list[str] | None,
) -> list[tuple[list[str], str]]:
    if not layers or set(layers) == {"frontend", "backend"}:
        return groups
    selected = set(layers)

    def included(path: str) -> bool:
        if "/" not in path:
            return True
        first = PurePosixPath(path).parts[0].casefold()
        return first in selected

    return [
        ([path for path in candidates if included(path)], reason)
        for candidates, reason in groups
    ]


def build_project_context(
    project_scan: ProjectScan | dict,
    tools: WorkspaceTools,
    *,
    max_files: int = 20,
    max_chars_per_file: int = 5_000,
    max_total_chars: int = 40_000,
    layers: list[str] | None = None,
) -> ProjectContext:
    """Select and read bounded source context using deterministic priorities."""

    if min(max_files, max_chars_per_file, max_total_chars) <= 0:
        raise ValueError("context limits must be positive")
    max_files = min(max_files, MAX_CONTEXT_FILES)
    max_chars_per_file = min(max_chars_per_file, MAX_CHARS_PER_FILE)
    max_total_chars = min(max_total_chars, MAX_TOTAL_CHARS)

    scan = (
        project_scan
        if isinstance(project_scan, ProjectScan)
        else ProjectScan.model_validate(project_scan)
    )
    safe_files = tools.list_files()
    safe_paths = set(safe_files)
    selected: list[ContextFile] = []
    seen: set[str] = set()
    warnings: list[str] = []
    total = 0

    groups = _filter_groups_by_layers(_candidate_groups(scan, safe_files), layers)
    for path, reason in _prioritized_candidates(groups):
        if path in seen or path not in safe_paths:
            continue
        if len(selected) >= max_files or total >= max_total_chars:
            break
        seen.add(path)
        try:
            original = tools.read_file(path)
        except WorkspaceReadError as exc:
            warnings.append(f"Skipped {path}: {exc}")
            continue

        allowed = min(max_chars_per_file, max_total_chars - total)
        included = original[:allowed]
        selected.append(
            ContextFile(
                path=path,
                reason=reason,
                content=included,
                original_characters=len(original),
                included_characters=len(included),
            )
        )
        total += len(included)

    return ProjectContext(
        project_name=scan.project_name,
        files=selected,
        file_count=len(selected),
        total_included_characters=total,
        limits={
            "max_files": max_files,
            "max_chars_per_file": max_chars_per_file,
            "max_total_chars": max_total_chars,
        },
        warnings=warnings,
    )
