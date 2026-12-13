"""Turn a report into a prompt an AI coding agent can act on."""

from __future__ import annotations

from okepy.checks.models import Severity
from okepy.checks.runner import Report

GUARDRAILS = """\
Ground rules:
- Fix only what is listed. Don't refactor unrelated code.
- Never print, log, copy or move secret values. Read them from environment variables instead.
- A leaked key stays valid until it's revoked. You can't revoke it, so list every key the user must rotate.
- Don't add new dependencies unless a fix needs one. If it does, use only well-known packages that exist on PyPI.
- When you're done, run `okepy check` again and make sure none of these findings come back."""


def fix_prompt(report: Report, include_low: bool = False) -> str:
    findings = [f for f in report.findings if include_low or f.severity != Severity.LOW]
    if not findings:
        return f"`okepy check` found nothing to fix in {report.project}. No changes needed.\n"

    scope = f" in the changes since `{report.since}`" if report.since else ""
    lines = [
        f"`okepy check` found {len(findings)} problem(s){scope} in this {report.framework} project "
        f"({report.project}). Fix them in the order below, most severe first.",
        "",
        GUARDRAILS,
        "",
    ]
    for i, f in enumerate(findings, start=1):
        lines += [
            f"## {i}. [{f.severity.value.upper()}] {f.title}",
            f"Location: {f.location}",
            f"Why it matters: {f.why}",
            f"How to fix: {f.fix}",
            f"(okepy rule: {f.rule})",
            "",
        ]
    lines.append(
        "Finish with a short summary: what you changed, which keys the user must rotate, "
        "and anything you couldn't fix."
    )
    return "\n".join(lines) + "\n"
