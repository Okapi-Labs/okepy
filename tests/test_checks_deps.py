"""Tests for dependency discovery."""

from __future__ import annotations

from pathlib import Path

from okepy.checks.deps import find_dependencies, normalize, parse_requirement


def test_normalize():
    assert normalize("Django_REST.framework") == "django-rest-framework"


def test_parse_requirement():
    assert parse_requirement("fastapi[all]>=0.110 ; python_version>'3.9'") == ("fastapi", ">=0.110")
    assert parse_requirement("requests==2.31.0  # http") == ("requests", "==2.31.0")
    assert parse_requirement("-r base.txt") is None
    assert parse_requirement("git+https://github.com/x/y.git") is None
    assert parse_requirement("mypkg @ https://example.com/x.whl") is None


def test_find_dependencies_with_lines(tmp_path: Path):
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "x"\ndependencies = [\n  "fastapi>=0.110",\n  "httpx==0.27.0",\n]\n'
        '[dependency-groups]\ndev = ["pytest"]\n'
    )
    (tmp_path / "requirements.txt").write_text("# deps\nDjango==5.0\n-r other.txt\n")
    deps = {(d.name, d.file, d.line, d.pinned) for d in find_dependencies(tmp_path)}
    assert ("fastapi", "pyproject.toml", 4, False) in deps
    assert ("httpx", "pyproject.toml", 5, True) in deps
    assert ("pytest", "pyproject.toml", 8, False) in deps
    assert ("django", "requirements.txt", 2, True) in deps


def test_poetry_dependencies(tmp_path: Path):
    (tmp_path / "pyproject.toml").write_text(
        '[tool.poetry.dependencies]\npython = "^3.11"\nflask = "3.0.0"\nlocal = {path = "../lib"}\n'
    )
    deps = {d.name: d for d in find_dependencies(tmp_path)}
    assert set(deps) == {"flask"}
    assert deps["flask"].pinned
