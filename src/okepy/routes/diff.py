"""Compare two route maps."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from okepy.checks.git import tree_at
from okepy.routes.extract import extract_routes
from okepy.routes.models import Route

ChangeKind = Literal["added", "removed", "lost-login", "lost-role-check", "gained-login"]


class RouteChange(BaseModel):
    kind: ChangeKind
    method: str
    path: str
    old: Route | None = None
    new: Route | None = None


def _by_method(routes: list[Route]) -> dict[tuple[str, str], Route]:
    out: dict[tuple[str, str], Route] = {}
    for r in routes:
        for m in r.methods:
            out.setdefault((m, r.path), r)
    return out


def diff_routes(old: list[Route], new: list[Route]) -> list[RouteChange]:
    before, after = _by_method(old), _by_method(new)
    changes: list[RouteChange] = []
    for key, route in after.items():
        prev = before.get(key)
        if prev is None:
            changes.append(RouteChange(kind="added", method=key[0], path=key[1], new=route))
        elif prev.auth == "required" and route.auth == "public":
            changes.append(
                RouteChange(kind="lost-login", method=key[0], path=key[1], old=prev, new=route)
            )
        elif prev.auth == "public" and route.auth == "required":
            changes.append(
                RouteChange(kind="gained-login", method=key[0], path=key[1], old=prev, new=route)
            )
        elif prev.role_check and route.auth == "required" and not route.role_check:
            changes.append(
                RouteChange(kind="lost-role-check", method=key[0], path=key[1], old=prev, new=route)
            )
    for key, route in before.items():
        if key not in after:
            changes.append(RouteChange(kind="removed", method=key[0], path=key[1], old=route))
    order = {"lost-login": 0, "lost-role-check": 1, "added": 2, "gained-login": 3, "removed": 4}
    return sorted(changes, key=lambda c: (order[c.kind], c.path, c.method))


def route_changes_since(root: Path, ref: str) -> list[RouteChange]:
    """Route changes between ``ref`` (merge-base with HEAD) and the working tree."""
    with tree_at(root, ref) as old_root:
        old = extract_routes(old_root) if old_root.is_dir() else []
    return diff_routes(old, extract_routes(root))
