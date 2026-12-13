"""The `okepy check` command."""

from __future__ import annotations

from enum import Enum
from pathlib import Path

import typer

from okepy.checks.git import GitError
from okepy.checks.models import Severity
from okepy.checks.render.prompt import fix_prompt
from okepy.checks.render.terminal import render
from okepy.checks.runner import run_checks
from okepy.utils.console import console, error


class FailOn(str, Enum):
    critical = "critical"
    high = "high"
    medium = "medium"
    low = "low"
    never = "never"


def should_fail(findings_severities: list[Severity], fail_on: FailOn) -> bool:
    if fail_on == FailOn.never:
        return False
    threshold = Severity(fail_on.value).rank
    return any(s.rank <= threshold for s in findings_severities)


def check_cmd(
    path: Path = typer.Argument(Path("."), help="Project folder to check."),
    since: str = typer.Option(
        None,
        "--since",
        help="Only report problems in lines changed since this git ref (e.g. main, HEAD~3), "
        "including uncommitted changes.",
    ),
    offline: bool = typer.Option(False, "--offline", help="Don't contact PyPI."),
    only: list[str] = typer.Option(
        None, "--only", help="Run only these checks (repeatable), e.g. --only secrets."
    ),
    fail_on: FailOn = typer.Option(
        FailOn.high, "--fail-on", help="Exit with code 1 if a finding is at least this severe."
    ),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Also show low-severity findings."),
    json_output: bool = typer.Option(False, "--json", help="Print the report as JSON."),
    prompt: bool = typer.Option(
        False,
        "--fix-prompt",
        help="Print a prompt for your AI agent instead of the report, e.g. `okepy check --fix-prompt | claude`.",
    ),
) -> None:
    """Check a Python backend for the mistakes AI coding agents make before you ship."""
    root = path.resolve()
    if not root.is_dir():
        error(f"Not a folder: {root}")
        raise typer.Exit(code=2)

    try:
        report = run_checks(root, offline=offline, since=since, only=only or None)
    except GitError as exc:
        error(str(exc))
        raise typer.Exit(code=2) from exc
    if json_output:
        print(report.model_dump_json(indent=2))
    elif prompt:
        print(fix_prompt(report, include_low=verbose), end="")
    else:
        render(report, console, verbose=verbose)

    if should_fail([f.severity for f in report.findings], fail_on):
        raise typer.Exit(code=1)
