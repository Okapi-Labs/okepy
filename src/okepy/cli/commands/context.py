"""The ``okepy context`` command.

Generates structured AI agent context files (AGENTS.md, CLAUDE.md, Cursor rules, Codex instructions)
to guide AI coding agents working on okepy-managed Python backends.
"""

from __future__ import annotations

from pathlib import Path

import typer

from okepy.core.context_gen import ContextGenerator
from okepy.utils.console import console, error


def context_cmd(
    agent: str = typer.Option(
        "agents",
        "--agent",
        "-a",
        help="Agent target ecosystem: agents | claude | cursor | codex | all",
    ),
    target: Path = typer.Option(
        None,
        "--target",
        "-t",
        help="Target directory (defaults to current working directory).",
    ),
    force: bool = typer.Option(
        False,
        "--force",
        "-f",
        help="Overwrite context files even if manually edited.",
    ),
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="Preview generated context files without writing to disk.",
    ),
) -> None:
    """Generate high-quality AI agent context files from project metadata."""
    root = target or Path.cwd()
    generator = ContextGenerator(root)

    agent_key = agent.lower()

    if agent_key == "all":
        targets = ["agents", "claude", "cursor", "codex"]
    elif agent_key in ("agents", "claude", "cursor", "codex"):
        targets = [agent_key]
    else:
        error(f"Unknown agent '{agent}'. Supported: agents, claude, cursor, codex, all.")
        raise typer.Exit(code=1)

    for t in targets:
        success, msg = generator.write_context_file(t, force=force, dry_run=dry_run)
        if success:
            if dry_run:
                console.print(f"[yellow]{msg}[/yellow]")
            else:
                console.print(f"[bold green]{msg}[/bold green]")
        else:
            error(msg)
