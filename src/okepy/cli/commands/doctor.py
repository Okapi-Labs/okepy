"""The ``okepy doctor`` command.

Diagnoses project health and offers safe, deterministic automatic remediation.
"""

from __future__ import annotations

from pathlib import Path

import typer

from okepy.core.doctor import DoctorEngine
from okepy.utils.console import console


def doctor_cmd(
    target: Path = typer.Option(
        None,
        "--target",
        "-t",
        help="Target directory (defaults to current working directory).",
    ),
    fix: bool = typer.Option(
        False,
        "--fix",
        help="Automatically remediate safe, deterministic, low-risk issues.",
    ),
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="Plan automatic fixes without making changes to disk.",
    ),
    yes: bool = typer.Option(
        False,
        "--yes",
        "-y",
        help="Bypass confirmation prompt when applying fixes.",
    ),
) -> None:
    """Diagnose project health and remediate low-risk issues safely."""
    root = target or Path.cwd()
    engine = DoctorEngine(root)
    report = engine.diagnose()

    console.print(f"[bold]Diagnosing project at:[/bold] [cyan]{root}[/cyan]\n")

    for check in report.checks:
        if check.status == "ok":
            console.print(f"[green]✓ {check.title}[/green]")
        else:
            if check.is_fixable and check.risk_level == "low":
                console.print(f"[yellow]! {check.title}[/yellow] — [dim]{check.detail}[/dim] (Auto-fixable)")
            else:
                console.print(f"[red]✗ {check.title}[/red] — [dim]{check.detail}[/dim] (Requires manual fix)")

    console.print()

    if not fix and report.fixable_issues:
        console.print("[dim]Run [bold]okepy doctor --fix[/bold] to safely fix low-risk issues.[/dim]")
        return

    if fix or dry_run:
        fixable = report.fixable_issues
        if not fixable:
            console.print("[green]No auto-fixable issues found.[/green]")
            return

        actions = engine.apply_fixes(report, dry_run=True)

        console.print("[bold]The following changes will be made:[/bold]\n")
        for i, act in enumerate(actions, 1):
            console.print(f"[cyan]{i}. {act}[/cyan]")
        console.print()

        if report.non_fixable_issues:
            console.print("[bold red]Note: The following dangerous/high-risk issues WILL NOT be automatically modified:[/bold red]")
            for c in report.non_fixable_issues:
                console.print(f"  [red]- {c.title}: {c.detail}[/red]")
            console.print()

        if dry_run:
            console.print("[yellow][Dry-run mode] No changes were written to disk.[/yellow]")
            return

        if not yes:
            confirmed = typer.confirm("Continue?", default=False)
            if not confirmed:
                console.print("[dim]Aborted doctor remediation.[/dim]")
                raise typer.Exit(code=0)

        engine.apply_fixes(report, dry_run=False)
        console.print("[bold green]✓ Successfully applied safe doctor remediations.[/bold green]")
