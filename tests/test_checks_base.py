"""Tests for the check models, file walker and registry."""

from __future__ import annotations

from pathlib import Path

import pytest

from okepy.checks import Check, CheckContext, Finding, Severity, register
from okepy.checks.base import _REGISTRY


def test_severity_order_and_penalty():
    assert Severity.CRITICAL.rank < Severity.HIGH.rank < Severity.MEDIUM.rank < Severity.LOW.rank
    assert Severity.CRITICAL.penalty > Severity.LOW.penalty


def test_finding_location():
    f = Finding(rule="x/y", title="t", severity=Severity.LOW, why="w", fix="f", file="a.py", line=3)
    assert f.location == "a.py:3"
    assert (
        Finding(rule="x", title="t", severity=Severity.LOW, why="w", fix="f").location == "project"
    )


def test_context_skips_venv_and_git(tmp_path: Path):
    (tmp_path / "app.py").write_text("x = 1\n")
    for skipped in (".venv", ".git", "node_modules"):
        (tmp_path / skipped).mkdir()
        (tmp_path / skipped / "junk.py").write_text("y = 2\n")
    ctx = CheckContext(root=tmp_path)
    assert [ctx.rel(p) for p in ctx.files()] == ["app.py"]


def test_binary_files_read_as_none(tmp_path: Path):
    (tmp_path / "img.png").write_bytes(b"\x89PNG\x00\x00binary")
    ctx = CheckContext(root=tmp_path)
    assert ctx.text(tmp_path / "img.png") is None


def test_register_requires_name():
    with pytest.raises(ValueError):

        @register
        class Nameless(Check):
            def run(self, ctx):
                return []

    @register
    class Dummy(Check):
        name = "dummy-test"

        def run(self, ctx):
            return []

    assert "dummy-test" in _REGISTRY
    del _REGISTRY["dummy-test"]
