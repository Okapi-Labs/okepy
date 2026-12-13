"""Pick the right extractors for a project and collect its routes."""

from __future__ import annotations

from pathlib import Path

from okepy.routes.models import Route
from okepy.routes.modules import ModuleIndex


def extract_routes(root: Path, index: ModuleIndex | None = None) -> list[Route]:
    """All routes found in the project, sorted by path then method."""
    index = index or ModuleIndex(root)
    routes: list[Route] = []
    extractors = _extractors()
    for marker, extractor in extractors:
        if any(marker in m.text for m in index):
            routes.extend(extractor(index))
    return sorted(routes, key=lambda r: (r.path, r.methods, r.handler))


def _extractors():
    from okepy.routes.django import extract_django
    from okepy.routes.fastapi import extract_fastapi
    from okepy.routes.flask import extract_flask

    return [("fastapi", extract_fastapi), ("flask", extract_flask), ("urlpatterns", extract_django)]
