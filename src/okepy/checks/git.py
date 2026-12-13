"""Small git helpers. Every function degrades gracefully when git or a repo is missing."""

from __future__ import annotations

import subprocess
from functools import lru_cache
from pathlib import Path


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None


def is_repo(root: Path) -> bool:
    res = _git(root, "rev-parse", "--is-inside-work-tree")
    return bool(res and res.returncode == 0 and res.stdout.strip() == "true")


@lru_cache(maxsize=8)
def tracked_files(root: Path) -> frozenset[str] | None:
    """Paths tracked by git (relative, forward slashes), or None if not a repo."""
    if not is_repo(root):
        return None
    res = _git(root, "ls-files", "-z")
    if not res or res.returncode != 0:
        return None
    return frozenset(p for p in res.stdout.split("\0") if p)


def is_ignored(root: Path, rel_path: str) -> bool | None:
    """True if git ignores the path, None if not a repo."""
    if not is_repo(root):
        return None
    res = _git(root, "check-ignore", "-q", rel_path)
    return bool(res and res.returncode == 0)
