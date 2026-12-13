"""Tests for the dependency trust pack (PyPI is faked, no network)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from okepy.checks import CheckContext
from okepy.checks.packs.dependencies import DependencyTrustCheck
from okepy.checks.pypi import PackageInfo, PyPIClient, _from_json

OLD = "2015-01-01T00:00:00Z"
NEW = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()


class FakeClient(PyPIClient):
    def __init__(self, known: dict[str, PackageInfo | None]) -> None:
        self.known = known
        self.calls: list[str] = []

    def lookup(self, name: str) -> PackageInfo | None:
        self.calls.append(name)
        return self.known.get(name, PackageInfo(name=name, exists=False))


def run(tmp_path: Path, client: FakeClient, offline: bool = False) -> list[str]:
    ctx = CheckContext(root=tmp_path, offline=offline)
    return sorted(f.rule for f in DependencyTrustCheck(client).run(ctx))


def test_flags_hallucinated_and_new_packages(tmp_path: Path):
    (tmp_path / "requirements.txt").write_text(
        "fastapi==0.110.0\nfastapi-auth-magic==1.0\nshiny-new==0.1\n"
    )
    client = FakeClient(
        {
            "fastapi": PackageInfo("fastapi", True, OLD, 100),
            "shiny-new": PackageInfo("shiny-new", True, NEW, 1),
        }
    )
    assert run(tmp_path, client) == ["deps/brand-new-package", "deps/not-on-pypi"]


def test_unreachable_pypi_is_not_a_finding(tmp_path: Path):
    (tmp_path / "requirements.txt").write_text("requests==2.0\n")
    assert run(tmp_path, FakeClient({"requests": None})) == []


def test_offline_skips_network_but_checks_pinning(tmp_path: Path):
    (tmp_path / "requirements.txt").write_text("requests\nflask>=3\n")
    client = FakeClient({})
    assert run(tmp_path, client, offline=True) == ["deps/unpinned"]
    assert client.calls == []


def test_lockfile_silences_unpinned(tmp_path: Path):
    (tmp_path / "pyproject.toml").write_text('[project]\nname="x"\ndependencies=["requests"]\n')
    (tmp_path / "uv.lock").write_text("")
    assert run(tmp_path, FakeClient({}), offline=True) == []


def test_allow_list(tmp_path: Path):
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname="x"\ndependencies=["acme-internal==1.0"]\n[tool.okepy]\nallow-packages=["acme_internal"]\n'
    )
    assert run(tmp_path, FakeClient({})) == []


def test_from_json_and_cache(tmp_path: Path):
    data = {
        "info": {"project_urls": {"Source": "https://github.com/x/y"}, "home_page": ""},
        "releases": {
            "1.0": [{"upload_time_iso_8601": OLD}],
            "2.0": [],
            "1.1": [{"upload_time_iso_8601": NEW}],
        },
    }
    info = _from_json("y", data)
    assert info.first_release == OLD and info.release_count == 2 and info.has_source_url
    assert info.age_days and info.age_days > 365

    client = PyPIClient(cache=tmp_path)
    client._store(info)
    assert client._cached("y") == info
    cached = json.loads((tmp_path / "y.json").read_text())
    assert cached["exists"] is True


def test_typosquat_names(tmp_path: Path):
    from okepy.checks.typosquat import edit_distance, lookalike_of

    assert edit_distance("reqeusts", "requests") == 1
    assert lookalike_of("reqeusts") == "requests"
    assert lookalike_of("py-jwt") == "pyjwt"
    assert lookalike_of("djangorestframwork") == "djangorestframework"
    assert lookalike_of("requests") is None
    assert lookalike_of("my-company-utils") is None

    (tmp_path / "requirements.txt").write_text("reqeusts==2.0\n")
    assert run(tmp_path, FakeClient({}), offline=True) == ["deps/typosquat"]


def test_missing_lookalike_suggests_real_package(tmp_path: Path):
    from okepy.checks import CheckContext as Ctx

    (tmp_path / "requirements.txt").write_text("reqeusts==2.0\n")
    found = DependencyTrustCheck(FakeClient({})).run(Ctx(root=tmp_path))
    missing = next(f for f in found if f.rule == "deps/not-on-pypi")
    assert "Did you mean `requests`?" in missing.fix
