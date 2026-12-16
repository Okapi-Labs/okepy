"""The ``okepy apply`` command.

Reconciles actual project state with desired configuration declared in okepy.yaml.
"""

from __future__ import annotations

from pathlib import Path

import typer

from okepy.core.reconciler import StateReconciler
from okepy.utils.console import console, error


def apply_cmd(
    target: Path = typer.Option(
        None,
        "--target",
        "-t",
        help="Target directory (defaults to current working directory).",
    ),
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="Plan reconciliation without making changes to disk.",
    ),
    yes: bool = typer.Option(
        False,
        "--yes",
        "-y",
        help="Bypass confirmation prompt when applying reconciliation.",
    ),
) -> None:
    """Reconcile actual project state with desired configuration in okepy.yaml."""
    root = target or Path.cwd()
    reconciler = StateReconciler(root)

    try:
        diff = reconciler.compute_diff()
    except FileNotFoundError as e:
        error(str(e))
        raise typer.Exit(code=1)

    if diff.is_in_sync:
        console.print("[bold green]✓ Project state is already in sync with okepy.yaml.[/bold green]")
        return

    console.print("[bold]Plan:[/bold]\n")
    for feat in diff.added_features:
        console.print(f"[green]+ {feat}[/green]")
    for mod in diff.modified_features:
        console.print(f"[yellow]~ {mod}[/yellow]")
    for feat in diff.removed_features:
        console.print(f"[red]- {feat}[/red]")
    console.print()

    if dry_run:
        console.print("[yellow][Dry-run mode] Reconciliation planned. No changes were applied.[/yellow]")
        return

    if not yes:
        confirmed = typer.confirm("Apply?", default=False)
        if not confirmed:
            console.print("[dim]Aborted application.[/dim]")
            raise typer.Exit(code=0)

    actions = reconciler.apply(dry_run=False)
    console.print("[bold green]✓ Successfully reconciled project state with okepy.yaml.[/bold green]")
    for act in actions:
        console.print(f"  [cyan]{act}[/cyan]")
