"""CLI subcommands for okepy skill."""

from __future__ import annotations

from pathlib import Path
import typer

from okepy.core.skill_manager import SkillManager
from okepy.utils.console import console

skill_app = typer.Typer(
    name="skill",
    help="Manage and install official okepy AI Agent Skills.",
    no_args_is_help=True,
)


@skill_app.command("list")
def list_skills_cmd(
    target: Path | None = typer.Option(
        None,
        "--target",
        "-t",
        help="Target directory context.",
    ),
) -> None:
    """List available AI Agent Skills."""
    manager = SkillManager(target)
    skills = manager.list_skills()

    console.print("[bold]Available skills:[/bold]\n")
    for skill in skills:
        console.print(f"  [green]✓[/green] [bold]{skill.name}[/bold]")
    console.print()


@skill_app.command("show")
def show_skill_cmd(
    name: str = typer.Argument("okepy", help="Skill name to view (defaults to okepy)."),
    target: Path | None = typer.Option(
        None,
        "--target",
        "-t",
        help="Target directory context.",
    ),
) -> None:
    """Show detailed instructions and file path for a skill."""
    manager = SkillManager(target)
    skill = manager.get_skill(name)

    if not skill or not skill.path.exists():
        console.print(f"[bold red]Error:[/bold red] Skill '{name}' not found.")
        raise typer.Exit(code=1)

    skill_md = skill.path / "SKILL.md"
    console.print(f"[bold green]Skill:[/bold green] {skill.name}")
    console.print(f"[bold blue]Path:[/bold blue] {skill.path}")
    console.print("-" * 50)
    if skill_md.exists():
        console.print(skill_md.read_text(encoding="utf-8"))
    else:
        console.print(f"Description: {skill.description}")


@skill_app.command("path")
def path_skill_cmd(
    name: str = typer.Argument("okepy", help="Skill name to look up."),
    target: Path | None = typer.Option(
        None,
        "--target",
        "-t",
        help="Target directory context.",
    ),
) -> None:
    """Print absolute path of a skill directory."""
    manager = SkillManager(target)
    skill = manager.get_skill(name)

    if not skill or not skill.path.exists():
        console.print(f"[bold red]Error:[/bold red] Skill '{name}' not found.")
        raise typer.Exit(code=1)

    console.print(str(skill.path.resolve()))


@skill_app.command("install")
def install_skill_cmd(
    name: str = typer.Argument("okepy", help="Skill name to install (defaults to okepy)."),
    agent: str | None = typer.Option(
        None,
        "--agent",
        "-a",
        help="Target agent environment: claude | cursor | codex | agents | gemini.",
    ),
    global_install: bool = typer.Option(
        False,
        "--global",
        "-g",
        help="Install skill globally in user home directory instead of local project directory.",
    ),
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="Preview installation targets without making changes on disk.",
    ),
    target: Path | None = typer.Option(
        None,
        "--target",
        "-t",
        help="Target project directory.",
    ),
) -> None:
    """Install an agent skill into supported agent environment directories."""
    manager = SkillManager(target)
    success, messages = manager.install_skill(
        skill_name=name,
        agent=agent,
        global_install=global_install,
        dry_run=dry_run,
        target_dir=target,
    )

    for msg in messages:
        if msg.startswith("✓"):
            console.print(f"[green]{msg}[/green]")
        elif msg.startswith("[Dry-run]"):
            console.print(f"[yellow]{msg}[/yellow]")
        else:
            console.print(msg)

    if not success:
        raise typer.Exit(code=1)
