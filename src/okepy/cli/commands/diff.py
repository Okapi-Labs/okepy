"""The ``okepy diff`` command.

Compares desired project state (okepy.yaml) with detected actual state and displays diffs.
"""

from __future__ import annotations

from pathlib import Path

import typer

from okepy.core.reconciler import StateReconciler
from okepy.utils.console import console, error


def diff_cmd(
    target: Path = typer.Option(
        None,
        "--target",
        "-t",
        help="Target directory (defaults to current working directory).",
    ),
    json_output: bool = typer.Option(
        False,
        "--json",
        "-j",
        help="Output state diff in machine-readable JSON format.",
    ),
) -> None:
    """Compare desired state (okepy.yaml) against detected actual project state."""
    root = target or Path.cwd()
    reconciler = StateReconciler(root)

    try:
        diff = reconciler.compute_diff()
    except FileNotFoundError as e:
        error(str(e))
        raise typer.Exit(code=1)

    if json_output:
        console.print(diff.to_json())
        return

    console.print(f"[bold]Project:[/bold] [cyan]{diff.project_name}[/cyan]\n")

    if diff.is_in_sync:
        console.print("[bold green]✓ Project state matches okepy.yaml desired configuration.[/bold green]")
        return

    for feat in diff.added_features:
        console.print(f"[green]+ {feat}[/green]")

    for mod in diff.modified_features:
        console.print(f"[yellow]~ {mod}[/yellow]")

    for feat in diff.removed_features:
        console.print(f"[red]- {feat}[/red]")

    console.print("\n[yellow]Configuration differs from desired state.[/yellow]")
    console.print("[dim]Use [bold]okepy apply[/bold] to reconcile.[/dim]")
