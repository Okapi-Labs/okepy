"""The `okepy routes` command."""

from __future__ import annotations

import json
from pathlib import Path

import typer
from rich.markup import escape
from rich.table import Table

from okepy.routes import Route, extract_routes
from okepy.routes.auth import is_admin_path, public_by_design
from okepy.utils.console import console, error

AUTH_LABEL = {
    "required": "[green]login[/]",
    "public": "[red]public[/]",
    "unknown": "[yellow]unknown[/]",
}


def auth_label(route: Route) -> str:
    if route.auth == "required" and route.role_check:
        return "[green]role[/]"
    if route.auth == "public" and public_by_design(route.path):
        return "[dim]public[/]"
    return AUTH_LABEL[route.auth]


def risky(route: Route) -> bool:
    """Public and accepts writes (or is an admin path), and isn't public on purpose."""
    if route.auth != "public" or public_by_design(route.path):
        return False
    return (
        route.writes
        or is_admin_path(route.path)
        or (route.csrf_exempt and route.methods == ["ANY"])
    )


def render_table(routes: list[Route], title: str) -> Table:
    table = Table(title=title, title_justify="left", border_style="dim", show_lines=False)
    table.add_column("Method", style="bold", no_wrap=True)
    table.add_column("Path", overflow="fold", ratio=3)
    table.add_column("Auth", no_wrap=True)
    table.add_column("Protected by", style="dim", overflow="fold", ratio=2)
    table.add_column("Handler", style="cyan", overflow="fold", ratio=2)
    table.add_column("Location", style="dim", overflow="fold", ratio=2)
    for r in routes:
        flag = "[bold red]! [/]" if risky(r) else ""
        table.add_row(
            ",".join(r.methods),
            flag + escape(r.path),
            auth_label(r),
            escape(r.auth_via or ""),
            escape(r.handler),
            f"{r.file}:{r.line}" if r.line else r.file,
        )
    return table


def summary(routes: list[Route]) -> str:
    total = len(routes)
    protected = sum(r.auth == "required" for r in routes)
    public = sum(r.auth == "public" for r in routes)
    unknown = sum(r.auth == "unknown" for r in routes)
    flagged = sum(risky(r) for r in routes)
    parts = [f"{total} routes", f"[green]{protected} need login[/]", f"[red]{public} public[/]"]
    if unknown:
        parts.append(f"[yellow]{unknown} unknown[/]")
    line = " · ".join(parts)
    if flagged:
        line += f"\n[bold red]![/] {flagged} public route(s) accept writes or look like admin routes. Run `okepy check` for details."
    return line


def routes_cmd(
    path: Path = typer.Argument(Path("."), help="Project folder."),
    json_output: bool = typer.Option(False, "--json", help="Print routes as JSON."),
    public_only: bool = typer.Option(
        False, "--public", help="Only show routes that don't need a login."
    ),
    framework: str = typer.Option(None, "--framework", help="Only show routes of one framework."),
) -> None:
    """List every endpoint in a FastAPI, Flask or Django project and whether it needs a login."""
    root = path.resolve()
    if not root.is_dir():
        error(f"Not a folder: {root}")
        raise typer.Exit(code=2)

    routes = extract_routes(root)
    if framework:
        routes = [r for r in routes if r.framework.lower() == framework.lower()]
    if public_only:
        routes = [r for r in routes if r.auth != "required"]

    if json_output:
        print(json.dumps([r.model_dump() for r in routes], indent=2))
        return
    if not routes:
        console.print(
            "No routes found. okepy reads FastAPI, Flask and Django (including DRF) projects."
        )
        return
    console.print(render_table(routes, f"Routes in {root.name}"))
    console.print(summary(routes))
