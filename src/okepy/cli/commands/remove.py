"""The ``okepy remove`` command.

Safely removes a modular feature (e.g. redis, celery, docker) from an existing project.
Checks for dependent features and warns before removal.
"""

from __future__ import annotations

from pathlib import Path

import typer

from okepy.core.remover import FeatureRemover
from okepy.utils.console import console, error


def remove_cmd(
    feature_name: str = typer.Argument(..., help="Feature to remove (e.g. redis, celery, docker)."),
    target: Path = typer.Option(
        None,
        "--target",
        "-t",
        help="Target directory (defaults to current working directory).",
    ),
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="Plan feature removal without deleting files.",
    ),
    yes: bool = typer.Option(
        False,
        "--yes",
        "-y",
        help="Bypass warnings and prompts when dependent features exist.",
    ),
) -> None:
    """Remove a feature from an existing Python backend project."""
    root = target or Path.cwd()
    remover = FeatureRemover(root, dry_run=dry_run)

    # Pre-check dependents to warn if interactive confirmation needed
    context = remover._resolve_context()
    dependents = remover.find_dependents(feature_name, context)

    if dependents and not yes and not dry_run:
        console.print(f"\n[yellow]{feature_name.capitalize()} is currently used by:[/yellow]")
        for dep in dependents:
            console.print(f"[yellow]- {dep}[/yellow]")
        console.print(f"[bold yellow]Removing {feature_name} may break dependent feature(s).[/bold yellow]\n")

        confirmed = typer.confirm("Continue?", default=False)
        if not confirmed:
            console.print("[dim]Aborted removal.[/dim]")
            raise typer.Exit(code=0)

    res = remover.remove(feature_name, force_dependents=yes)

    if res.status == "not_found":
        error(f"Unknown feature '{feature_name}'.")
        raise typer.Exit(code=1)
    elif res.status == "not_installed":
        console.print(f"[yellow]{res.messages[0]}[/yellow]")
    else:
        for msg in res.messages:
            if msg.startswith("✓"):
                console.print(f"[bold green]{msg}[/bold green]")
            elif msg.startswith("[Dry-run]"):
                console.print(f"[yellow]{msg}[/yellow]")
            else:
                console.print(f"  [cyan]{msg}[/cyan]")
