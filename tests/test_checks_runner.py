"""Tests for the check runner, scoring and verdicts."""

from __future__ import annotations

from pathlib import Path

from okepy.checks import Check, Finding, Severity
from okepy.checks.runner import dedupe, run_checks, score_for, verdict_for


def mk(sev: Severity, file: str = "a.py", line: int | None = 1, rule: str = "r/x") -> Finding:
    return Finding(rule=rule, title="t", severity=sev, why="w", fix="f", file=file, line=line)


def test_verdicts_and_score():
    assert verdict_for([]) == "ship"
    assert verdict_for([mk(Severity.LOW)]) == "ship"
    assert verdict_for([mk(Severity.MEDIUM)]) == "review"
    assert verdict_for([mk(Severity.LOW), mk(Severity.HIGH)]) == "block"
    assert score_for([]) == 100
    assert score_for([mk(Severity.CRITICAL)] * 5) == 0


def test_dedupe_keeps_most_severe_per_line():
    out = dedupe(
        [mk(Severity.HIGH, rule="a"), mk(Severity.CRITICAL, rule="b"), mk(Severity.LOW, line=2)]
    )
    assert sorted(f.rule for f in out) == ["b", "r/x"]


class Boom(Check):
    name = "boom"

    def run(self, ctx):
        raise RuntimeError("kaboom")


class One(Check):
    name = "one"

    def run(self, ctx):
        return [mk(Severity.MEDIUM)]


def test_crashing_check_is_reported_not_fatal(tmp_path: Path):
    report = run_checks(tmp_path, checks=[Boom(), One()])
    assert report.errors == {"boom": "RuntimeError: kaboom"}
    assert report.verdict == "review" and len(report.findings) == 1


def test_only_filter(tmp_path: Path):
    report = run_checks(tmp_path, checks=[Boom(), One()], only=["one"])
    assert report.checks_run == ["one"] and not report.errors


def test_full_offline_scan_of_clean_project(tmp_path: Path):
    (tmp_path / "main.py").write_text("print('hi')\n")
    report = run_checks(tmp_path, offline=True)
    assert report.verdict == "ship" and report.score == 100
    assert {"secrets", "agent-files", "dependencies", "production-config"} <= set(report.checks_run)
