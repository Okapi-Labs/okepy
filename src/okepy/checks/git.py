"""Small git helpers. Every function degrades gracefully when git or a repo is missing."""

from __future__ import annotations

import io
import re
import subprocess
import tarfile
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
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


class GitError(RuntimeError):
    """Raised when a diff can't be computed (not a repo, unknown ref, ...)."""


HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


def parse_diff(diff: str) -> dict[str, set[int]]:
    """Map each file in a `git diff -U0` to the line numbers it added or changed."""
    changed: dict[str, set[int]] = {}
    current: str | None = None
    for line in diff.splitlines():
        if line.startswith("+++ "):
            path = line[4:].strip()
            current = path[2:] if path.startswith("b/") else None
            if current is not None:
                changed.setdefault(current, set())
        elif current is not None and (m := HUNK.match(line)):
            start, count = int(m.group(1)), int(m.group(2) or "1")
            changed[current].update(range(start, start + count))
    return changed


def merge_base(root: Path, ref: str) -> str:
    """The commit to compare against: merge-base of ``ref`` and HEAD, or ``ref`` itself."""
    if not is_repo(root):
        raise GitError(f"{root} is not a git repository")
    base = _git(root, "merge-base", ref, "HEAD")
    if base and base.returncode == 0:
        return base.stdout.strip()
    verify = _git(root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    if not verify or verify.returncode != 0:
        raise GitError(f"Unknown git ref: {ref}")
    return ref


def changed_lines(root: Path, ref: str) -> dict[str, set[int] | None]:
    """Lines added or changed since ``ref`` (its merge-base with HEAD), including uncommitted work.

    A value of None means the whole file is new (untracked).
    """
    if not is_repo(root):
        raise GitError(f"{root} is not a git repository")
    base_ref = merge_base(root, ref)
    # --relative: paths relative to `root` (which may be a subfolder of the repo), like findings.
    diff = _git(
        root,
        "diff",
        "-U0",
        "--no-color",
        "--no-ext-diff",
        "--relative",
        "--diff-filter=ACMR",
        base_ref,
    )
    if not diff or diff.returncode != 0:
        raise GitError(f"git diff failed: {diff.stderr.strip() if diff else 'git not found'}")
    result: dict[str, set[int] | None] = dict(parse_diff(diff.stdout))

    untracked = _git(root, "ls-files", "--others", "--exclude-standard", "-z")
    if untracked and untracked.returncode == 0:
        for path in untracked.stdout.split("\0"):
            if path:
                result[path] = None
    return result


@contextmanager
def tree_at(root: Path, ref: str) -> Iterator[Path]:
    """Check out the files of ``root`` as they were at ``ref`` (merge-base) into a temporary folder."""
    base = merge_base(root, ref)
    try:
        res = subprocess.run(
            ["git", "-C", str(root), "archive", "--format=tar", base, "--", "."],
            capture_output=True,
            timeout=120,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise GitError(f"git archive failed: {exc}") from exc
    if res.returncode != 0:
        raise GitError(f"git archive failed: {res.stderr.decode(errors='replace').strip()}")
    with tempfile.TemporaryDirectory(prefix="okepy-ref-") as tmp:
        with tarfile.open(fileobj=io.BytesIO(res.stdout)) as tar:
            members = [
                m
                for m in tar.getmembers()
                if (m.isfile() or m.isdir())
                and not m.name.startswith(("/", ".."))
                and ".." not in Path(m.name).parts
            ]
            if hasattr(tarfile, "data_filter"):
                tar.extractall(tmp, members=members, filter="data")
            else:  # Python < 3.10.12: members are already filtered above
                tar.extractall(tmp, members=members)
        # Run from `root`, `git archive -- .` stores paths relative to root.
        yield Path(tmp)
