"""Walking and reading project files safely."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "env",
    ".env.d",
    "node_modules",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".tox",
    ".nox",
    "dist",
    "build",
    "site-packages",
    ".idea",
    ".vscode",
    "staticfiles",
    ".next",
    "coverage",
    "htmlcov",
}
MAX_FILE_BYTES = 1_000_000


def iter_files(root: Path) -> Iterator[Path]:
    """Yield every file under root, skipping dependency, cache and VCS folders."""
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.endswith(".egg-info")]
        for name in filenames:
            yield Path(dirpath) / name


def read_text(path: Path) -> str | None:
    """Return file text, or None if it's too big, binary or unreadable."""
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            return None
        data = path.read_bytes()
    except OSError:
        return None
    if b"\x00" in data[:4096]:
        return None
    return data.decode("utf-8", errors="replace")


def rel(path: Path, root: Path) -> str:
    """Path relative to root, with forward slashes."""
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()
