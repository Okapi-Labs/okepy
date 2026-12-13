"""Run every check against a project and build a report."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from okepy.checks.base import Check, CheckContext, all_checks
from okepy.checks.git import changed_lines
from okepy.checks.ignores import apply_ignores
from okepy.checks.models import Finding, Severity

Verdict = Literal["ship", "review", "block"]


class Report(BaseModel):
    """Result of `okepy check`."""

    project: str
    root: str
    framework: str = "None"
    score: int = Field(ge=0, le=100)
    verdict: Verdict
    findings: list[Finding] = Field(default_factory=list)
    checks_run: list[str] = Field(default_factory=list)
    errors: dict[str, str] = Field(
        default_factory=dict, description="Checks that crashed, with the error."
    )
    since: str | None = None
    offline: bool = False

    def count(self, severity: Severity) -> int:
        return sum(1 for f in self.findings if f.severity == severity)


def score_for(findings: list[Finding]) -> int:
    return max(0, 100 - sum(f.severity.penalty for f in findings))


def verdict_for(findings: list[Finding]) -> Verdict:
    worst = min((f.severity.rank for f in findings), default=None)
    if worst is None or worst >= Severity.LOW.rank:
        return "ship"
    if worst <= Severity.HIGH.rank:
        return "block"
    return "review"


def dedupe(findings: list[Finding]) -> list[Finding]:
    """Keep one finding per file+line (the most severe); project-level findings are kept by rule+title."""
    best: dict[tuple, Finding] = {}
    for f in findings:
        key = (f.file, f.line) if f.line else (f.file, f.rule, f.title)
        if key not in best or f.severity.rank < best[key].severity.rank:
            best[key] = f
    return list(best.values())


def sort_findings(findings: list[Finding]) -> list[Finding]:
    return sorted(findings, key=lambda f: (f.severity.rank, f.file or "", f.line or 0, f.rule))


def in_changes(finding: Finding, changed: dict[str, set[int] | None]) -> bool:
    """True if the finding sits in a changed file (and on a changed line, when it has one)."""
    if finding.from_diff:
        return True
    if finding.file is None or finding.file not in changed:
        return False
    lines = changed[finding.file]
    return lines is None or finding.line is None or finding.line in lines


def run_checks(
    root: Path,
    *,
    offline: bool = False,
    since: str | None = None,
    checks: list[Check] | None = None,
    only: list[str] | None = None,
) -> Report:
    """Scan ``root`` and return a Report."""
    from okepy.inspector.engine import ProjectInspector

    root = root.resolve()
    changed = changed_lines(root, since) if since else None  # raises GitError
    profile = ProjectInspector(root).inspect()
    ctx = CheckContext(
        root=root,
        framework=profile.framework,
        dependencies=profile.dependencies,
        offline=offline,
        changed_files=set(changed) if changed is not None else None,
        since=since,
    )

    selected = checks if checks is not None else all_checks()
    if only:
        selected = [c for c in selected if c.name in only]

    findings: list[Finding] = []
    errors: dict[str, str] = {}
    for check in selected:
        try:
            findings.extend(check.run(ctx))
        except Exception as exc:  # a broken check must never hide the others
            errors[check.name] = f"{type(exc).__name__}: {exc}"

    findings = apply_ignores(findings, root)
    if changed is not None:
        findings = [f for f in findings if in_changes(f, changed)]
    findings = sort_findings(dedupe(findings))
    return Report(
        project=root.name,
        root=str(root),
        framework=profile.framework,
        score=score_for(findings),
        verdict=verdict_for(findings),
        findings=findings,
        checks_run=[c.name for c in selected],
        errors=errors,
        offline=offline,
        since=since,
    )
