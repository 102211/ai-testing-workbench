from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from testing_workbench.security import (
    SensitiveFileError,
    WorkspaceSecurityError,
    contains_ignored_directory,
    is_denied_file,
    resolve_workspace_file,
    validate_relative_path,
)


class WorkspaceReadError(ValueError):
    """Raised when a safe workspace file cannot be read as bounded UTF-8 text."""


class WorkspaceTools:
    def __init__(
        self,
        workspace_root: Path,
        *,
        ignored_directories: list[str],
        denied_file_patterns: list[str],
        max_file_size_bytes: int = 50 * 1024,
    ) -> None:
        self.workspace_root = workspace_root.resolve(strict=True)
        self.ignored_directories = ignored_directories
        self.denied_file_patterns = denied_file_patterns
        self.max_file_size_bytes = min(max_file_size_bytes, 50 * 1024)

    @staticmethod
    def _is_link_or_junction(path: Path) -> bool:
        is_junction = getattr(path, "is_junction", None)
        return path.is_symlink() or bool(is_junction and is_junction())

    def list_files(self, relative_directory: str | Path | None = None) -> list[str]:
        if relative_directory in {None, "", "."}:
            start = self.workspace_root
        else:
            relative = validate_relative_path(relative_directory)
            if contains_ignored_directory(relative, self.ignored_directories):
                raise SensitiveFileError("directory is ignored by workspace policy")
            try:
                start = (self.workspace_root / relative).resolve(strict=True)
                start.relative_to(self.workspace_root)
            except (FileNotFoundError, OSError, ValueError) as exc:
                raise WorkspaceSecurityError("directory escapes or does not exist in workspace") from exc
            if not start.is_dir():
                raise WorkspaceSecurityError("list_files target is not a directory")

        results: list[str] = []
        ignored = {item.casefold() for item in self.ignored_directories}
        for current_root, directories, files in os.walk(start, followlinks=False):
            current = Path(current_root)
            safe_directories: list[str] = []
            for directory in directories:
                candidate = current / directory
                if directory.casefold() in ignored or self._is_link_or_junction(candidate):
                    continue
                try:
                    resolved = candidate.resolve(strict=True)
                    resolved.relative_to(self.workspace_root)
                except (FileNotFoundError, OSError, ValueError):
                    continue
                safe_directories.append(directory)
            directories[:] = safe_directories

            for filename in files:
                candidate = current / filename
                relative = candidate.relative_to(self.workspace_root)
                if contains_ignored_directory(relative, self.ignored_directories):
                    continue
                if is_denied_file(relative, self.denied_file_patterns) or self._is_link_or_junction(candidate):
                    continue
                try:
                    resolved = candidate.resolve(strict=True)
                    resolved.relative_to(self.workspace_root)
                except (FileNotFoundError, OSError, ValueError):
                    continue
                if resolved.is_file():
                    results.append(relative.as_posix())
        return sorted(results, key=str.casefold)

    def read_file(self, relative_path: str | Path) -> str:
        target = resolve_workspace_file(
            self.workspace_root,
            relative_path,
            ignored_directories=self.ignored_directories,
            denied_file_patterns=self.denied_file_patterns,
        )
        size = target.stat().st_size
        if size > self.max_file_size_bytes:
            raise WorkspaceReadError(
                f"file exceeds {self.max_file_size_bytes} byte read limit"
            )
        data = target.read_bytes()
        if b"\x00" in data:
            raise WorkspaceReadError("binary files cannot be read")
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise WorkspaceReadError("file is not valid UTF-8 text") from exc

    def search_code(
        self,
        query: str,
        *,
        relative_directory: str | Path | None = None,
        case_sensitive: bool = False,
        max_results: int = 100,
    ) -> list[dict[str, Any]]:
        if not query:
            raise ValueError("search query cannot be empty")
        limit = max(1, min(max_results, 1000))
        needle = query if case_sensitive else query.casefold()
        matches: list[dict[str, Any]] = []
        for relative_path in self.list_files(relative_directory):
            try:
                content = self.read_file(relative_path)
            except (WorkspaceReadError, WorkspaceSecurityError):
                continue
            for line_number, line in enumerate(content.splitlines(), start=1):
                haystack = line if case_sensitive else line.casefold()
                if needle in haystack:
                    matches.append(
                        {
                            "path": relative_path,
                            "line": line_number,
                            "text": line.strip()[:500],
                        }
                    )
                    if len(matches) >= limit:
                        return matches
        return matches
