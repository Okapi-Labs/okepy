"""The ``okepy add`` command.

Adds a modular feature (e.g. auth, redis, celery, docker, postgres) to an existing project.
"""

from __future__ import annotations

from pathlib import Path

import typer

from okepy.core.installer import FeatureInstaller
from okepy.utils.console import console, error


def add_cmd(
    feature_name: str = typer.Argument(..., help="Feature to add (e.g. redis, celery, docker, postgres, auth)."),
    target: Path = typer.Option(
        None,
        "--target",
        "-t",
        help="Target directory (defaults to current working directory).",
    ),
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="Plan feature addition without writing files.",
    ),
) -> None:
    """Add a feature to an existing Python backend project."""
    root = target or Path.cwd()
    installer = FeatureInstaller(root, dry_run=dry_run)
    results = installer.install(feature_name)

    for res in results:
        if res.status == "not_found":
            error(f"Unknown feature '{res.feature_name}'.")
            raise typer.Exit(code=1)
        elif res.status == "incompatible":
            error(f"Feature '{res.feature_name}' is not compatible with this project.")
            raise typer.Exit(code=1)
        elif res.status == "already_configured":
            for msg in res.messages:
                console.print(f"[green]{msg}[/green]")
        else:
            for msg in res.messages:
                if msg.startswith("✓"):
                    console.print(f"[bold green]{msg}[/bold green]")
                elif msg.startswith("[Dry-run]"):
                    console.print(f"[yellow]{msg}[/yellow]")
                else:
                    console.print(f"  [cyan]{msg}[/cyan]")
