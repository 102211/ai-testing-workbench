from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

from testing_workbench.security import WorkspaceSecurityError, sanitize_project_name


_SAFE_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")
_SAFE_RUN_ID = re.compile(r"^[A-Za-z0-9_-]+$")


def _ensure_inside(root: Path, target: Path) -> None:
    try:
        target.resolve().relative_to(root.resolve())
    except ValueError as exc:
        raise WorkspaceSecurityError("artifact target escapes its configured root") from exc


def atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as temporary:
            temporary.write(content)
            temporary.flush()
            os.fsync(temporary.fileno())
            temporary_name = temporary.name
        os.replace(temporary_name, path)
    finally:
        if temporary_name and Path(temporary_name).exists():
            Path(temporary_name).unlink()


def atomic_write_json(path: Path, value: Any) -> None:
    serialized = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    atomic_write_text(path, serialized)


def create_run_directory(artifact_root: Path, project_name: str, run_id: str) -> Path:
    if not _SAFE_RUN_ID.fullmatch(run_id):
        raise WorkspaceSecurityError("run_id contains unsafe characters")
    artifact_root = artifact_root.resolve()
    project_slug = sanitize_project_name(project_name)
    run_directory = artifact_root / project_slug / "runs" / run_id
    _ensure_inside(artifact_root, run_directory)
    run_directory.mkdir(parents=True, exist_ok=False)
    return run_directory


def write_artifact(run_directory: Path, filename: str, content: Any) -> Path:
    if (
        not filename
        or filename in {".", ".."}
        or "/" in filename
        or "\\" in filename
        or not _SAFE_NAME.fullmatch(filename)
    ):
        raise WorkspaceSecurityError("artifact filename must be a safe basename")
    target = run_directory / filename
    _ensure_inside(run_directory, target)
    if filename.endswith(".json"):
        atomic_write_json(target, content)
    elif isinstance(content, str):
        atomic_write_text(target, content)
    else:
        raise TypeError("non-JSON artifacts require string content")
    return target

