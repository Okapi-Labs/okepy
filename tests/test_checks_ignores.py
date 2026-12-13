"""Tests for inline and configured ignores."""

from __future__ import annotations

from pathlib import Path

from okepy.checks import Finding, Severity
from okepy.checks.ignores import inline_ignored, rule_matches
from okepy.checks.runner import run_checks


def f(rule: str) -> Finding:
    return Finding(
        rule=rule, title="t", severity=Severity.HIGH, why="w", fix="x", file="a.py", line=1
    )


def test_rule_matching():
    assert rule_matches("secrets/aws-access-key", "secrets")
    assert rule_matches("secrets/aws-access-key", "secrets/*")
    assert rule_matches("secrets/aws-access-key", "secrets/aws-access-key")
    assert not rule_matches("secrets/aws-access-key", "secret")
    assert not rule_matches("deps/unpinned", "")


def test_inline_comments():
    assert inline_ignored(f("config/app-debug-on"), "app.debug = True  # okepy: ignore")
    assert inline_ignored(f("config/app-debug-on"), "x  # okepy: ignore[config/app-debug-on]")
    assert inline_ignored(f("config/app-debug-on"), "x  # okepy: ignore[secrets, config]")
    assert not inline_ignored(f("config/app-debug-on"), "x  # okepy: ignore[secrets]")
    assert not inline_ignored(f("config/app-debug-on"), "x = 1")


def test_ignores_applied_in_scan(tmp_path: Path):
    (tmp_path / "app.py").write_text(
        "app.debug = True  # okepy: ignore[config/app-debug-on]\nCORS(app)\n"
    )
    (tmp_path / "requirements.txt").write_text("flask\n")
    (tmp_path / "pyproject.toml").write_text('[tool.okepy]\nignore = ["deps/unpinned"]\n')
    rules = {x.rule for x in run_checks(tmp_path, offline=True).findings}
    assert rules == {"config/cors-allow-all"}
