from __future__ import annotations

import fnmatch
import hashlib
import os
import re
from pathlib import Path, PureWindowsPath
from typing import Iterable


class WorkspaceSecurityError(ValueError):
    """Raised when a workspace operation crosses an allowed boundary."""


class SensitiveFileError(WorkspaceSecurityError):
    """Raised when a denied or ignored file is requested."""


def _normal(path: Path) -> str:
    return os.path.normcase(str(path))


def _is_within(root: Path, target: Path, *, allow_equal: bool = True) -> bool:
    root_value = _normal(root)
    target_value = _normal(target)
    try:
        common = os.path.commonpath([root_value, target_value])
    except ValueError:
        return False
    if os.path.normcase(common) != root_value:
        return False
    return allow_equal or target_value != root_value


def _has_parent_reference(value: str | Path) -> bool:
    normalized = str(value).replace("\\", "/")
    return ".." in normalized.split("/")


def validate_workspace_path(workspace: str | Path, allowed_parent: str | Path) -> Path:
    raw_workspace = str(workspace)
    if _has_parent_reference(raw_workspace):
        raise WorkspaceSecurityError("workspace path cannot contain '..'")

    workspace_path = Path(workspace)
    parent_path = Path(allowed_parent)
    if not workspace_path.is_absolute():
        raise WorkspaceSecurityError("workspace path must be absolute")

    try:
        resolved_parent = parent_path.resolve(strict=True)
        resolved_workspace = workspace_path.resolve(strict=True)
    except (FileNotFoundError, OSError) as exc:
        raise WorkspaceSecurityError("workspace or allowed parent does not exist") from exc

    if not resolved_parent.is_dir() or not resolved_workspace.is_dir():
        raise WorkspaceSecurityError("workspace and allowed parent must be directories")
    if not _is_within(resolved_parent, resolved_workspace, allow_equal=False):
        raise WorkspaceSecurityError("workspace must be a child of allowed_parent")
    return resolved_workspace


def validate_relative_path(relative_path: str | Path) -> Path:
    raw = str(relative_path)
    windows_path = PureWindowsPath(raw)
    if not raw or raw in {".", "./", ".\\"}:
        raise WorkspaceSecurityError("a file-relative path is required")
    if Path(raw).is_absolute() or windows_path.is_absolute() or windows_path.drive or windows_path.root:
        raise WorkspaceSecurityError("absolute and drive-qualified paths are forbidden")
    if _has_parent_reference(raw):
        raise WorkspaceSecurityError("relative path cannot contain '..'")
    return Path(raw)


def is_denied_file(path: Path, patterns: Iterable[str]) -> bool:
    name = path.name.casefold()
    return any(fnmatch.fnmatch(name, pattern.casefold()) for pattern in patterns)


def contains_ignored_directory(path: Path, ignored_directories: Iterable[str]) -> bool:
    ignored = {item.casefold() for item in ignored_directories}
    return any(part.casefold() in ignored for part in path.parts)


def resolve_workspace_file(
    workspace_root: Path,
    relative_path: str | Path,
    *,
    ignored_directories: Iterable[str],
    denied_file_patterns: Iterable[str],
) -> Path:
    relative = validate_relative_path(relative_path)
    if contains_ignored_directory(relative, ignored_directories):
        raise SensitiveFileError("path belongs to an ignored directory")
    if is_denied_file(relative, denied_file_patterns):
        raise SensitiveFileError("file is denied by the workspace policy")

    try:
        target = (workspace_root / relative).resolve(strict=True)
    except (FileNotFoundError, OSError) as exc:
        raise WorkspaceSecurityError("requested workspace file does not exist") from exc
    if not _is_within(workspace_root, target, allow_equal=False):
        raise WorkspaceSecurityError("resolved file escapes the workspace")
    if not target.is_file():
        raise WorkspaceSecurityError("requested path is not a file")
    return target


def sanitize_project_name(name: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9_-]+", "-", name.strip().lower())
    slug = re.sub(r"[-_]{2,}", "-", slug).strip("-_")
    if slug:
        return slug[:80]
    digest = hashlib.sha256(name.encode("utf-8")).hexdigest()[:8]
    return f"project-{digest}"


def ensure_separate_roots(workspace_root: Path, artifact_root: Path, project_root: Path) -> None:
    resolved_artifact = artifact_root.resolve()
    resolved_project = project_root.resolve()
    if not _is_within(resolved_project, resolved_artifact):
        raise WorkspaceSecurityError("artifact root must be inside the workbench project")
    if _is_within(workspace_root, resolved_artifact) or _is_within(resolved_artifact, workspace_root):
        raise WorkspaceSecurityError("artifact and workspace roots must be separate")

