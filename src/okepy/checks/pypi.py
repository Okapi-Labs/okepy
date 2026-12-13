"""Minimal, cached PyPI JSON API client (standard library only)."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from okepy import __version__

PYPI_URL = os.environ.get("OKEPY_PYPI_URL", "https://pypi.org/pypi")
CACHE_TTL = 24 * 3600
MISSING_TTL = 3600


@dataclass
class PackageInfo:
    name: str
    exists: bool
    first_release: str | None = None  # ISO timestamp of the oldest uploaded file
    release_count: int = 0
    has_source_url: bool = False

    @property
    def age_days(self) -> int | None:
        if not self.first_release:
            return None
        first = datetime.fromisoformat(self.first_release.replace("Z", "+00:00"))
        return (datetime.now(timezone.utc) - first).days


def cache_dir() -> Path:
    base = (
        os.environ.get("OKEPY_CACHE_DIR")
        or os.environ.get("XDG_CACHE_HOME")
        or str(Path.home() / ".cache")
    )
    return Path(base) / "okepy" / "pypi"


def _from_json(name: str, data: dict) -> PackageInfo:
    uploads: list[str] = []
    for files in data.get("releases", {}).values():
        uploads += [f["upload_time_iso_8601"] for f in files if f.get("upload_time_iso_8601")]
    urls = data.get("info", {}).get("project_urls") or {}
    home = data.get("info", {}).get("home_page") or ""
    has_source = any(
        "github.com" in u or "gitlab.com" in u or "codeberg.org" in u
        for u in [*urls.values(), home]
    )
    return PackageInfo(
        name=name,
        exists=True,
        first_release=min(uploads) if uploads else None,
        release_count=len([v for v, files in data.get("releases", {}).items() if files]),
        has_source_url=has_source,
    )


class PyPIClient:
    """Looks packages up on PyPI with an on-disk cache. Returns None when PyPI can't be reached."""

    def __init__(self, cache: Path | None = None, timeout: float = 8.0) -> None:
        self.cache = cache or cache_dir()
        self.timeout = timeout

    def _cached(self, name: str) -> PackageInfo | None:
        path = self.cache / f"{name}.json"
        try:
            raw = json.loads(path.read_text())
        except (OSError, ValueError):
            return None
        ttl = CACHE_TTL if raw.get("exists") else MISSING_TTL
        if time.time() - raw.pop("_fetched", 0) > ttl:
            return None
        return PackageInfo(**raw)

    def _store(self, info: PackageInfo) -> None:
        try:
            self.cache.mkdir(parents=True, exist_ok=True)
            (self.cache / f"{info.name}.json").write_text(
                json.dumps({**asdict(info), "_fetched": time.time()})
            )
        except OSError:
            pass

    def lookup(self, name: str) -> PackageInfo | None:
        cached = self._cached(name)
        if cached:
            return cached
        req = urllib.request.Request(
            f"{PYPI_URL}/{name}/json",
            headers={"User-Agent": f"okepy/{__version__}", "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                info = _from_json(name, json.load(resp))
        except urllib.error.HTTPError as exc:
            if exc.code != 404:
                return None
            info = PackageInfo(name=name, exists=False)
        except (urllib.error.URLError, OSError, ValueError):
            return None
        self._store(info)
        return info

    def lookup_many(self, names: list[str]) -> dict[str, PackageInfo | None]:
        unique = sorted(set(names))
        with ThreadPoolExecutor(max_workers=8) as pool:
            return dict(zip(unique, pool.map(self.lookup, unique), strict=True))
