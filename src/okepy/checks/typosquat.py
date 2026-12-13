"""Detect package names that are one small edit away from a popular package."""

from __future__ import annotations

from functools import lru_cache
from importlib import resources


@lru_cache(maxsize=1)
def popular_packages() -> frozenset[str]:
    text = (
        resources.files("okepy.checks")
        .joinpath("data/popular_packages.txt")
        .read_text(encoding="utf-8")
    )
    return frozenset(
        ln.strip() for ln in text.splitlines() if ln.strip() and not ln.startswith("#")
    )


def edit_distance(a: str, b: str, limit: int = 2) -> int:
    """Optimal string alignment distance (insert, delete, substitute, swap neighbours)."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    prev2: list[int] = []
    prev = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        prev2, prev = prev, cur
    return prev[-1]


def _squashed(name: str) -> str:
    return name.replace("-", "")


def lookalike_of(name: str) -> str | None:
    """Return the popular package that ``name`` imitates, or None."""
    popular = popular_packages()
    if name in popular or len(name) < 5:
        return None
    for target in popular:
        if len(target) < 5:
            continue
        if _squashed(name) == _squashed(target):
            return target  # e.g. "py-jwt" vs "pyjwt"
        if edit_distance(name, target, limit=1) == 1:
            return target
    return None
