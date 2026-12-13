"""The `okepy routes` command."""

from __future__ import annotations

import json
from pathlib import Path

import typer
from rich.markup import escape
from rich.table import Table

from okepy.checks.git import GitError
from okepy.routes import Route, extract_routes
from okepy.routes.auth import is_admin_path, public_by_design
from okepy.routes.diff import RouteChange, route_changes_since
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


CHANGE_STYLE = {
    "lost-login": ("[bold red]✗ lost login[/]", "new"),
    "lost-role-check": ("[red]! lost role check[/]", "new"),
    "added": ("[cyan]+ added[/]", "new"),
    "gained-login": ("[green]✓ gained login[/]", "new"),
    "removed": ("[dim]- removed[/]", "old"),
}


def render_changes(changes: list[RouteChange], ref: str) -> None:
    if not changes:
        console.print(f"No route changes since [bold]{escape(ref)}[/].")
        return
    table = Table(title=f"Route changes since {ref}", title_justify="left", border_style="dim")
    table.add_column("Change", no_wrap=True)
    table.add_column("Method", style="bold", no_wrap=True)
    table.add_column("Path", overflow="fold")
    table.add_column("Auth now", no_wrap=True)
    table.add_column("Details", style="dim", overflow="fold")
    table.add_column("Location", style="dim", overflow="fold")
    for c in changes:
        label, side = CHANGE_STYLE[c.kind]
        route = c.new if side == "new" else c.old
        details = ""
        if c.kind in ("lost-login", "lost-role-check") and c.old:
            details = f"was {c.old.auth_via}"
        elif c.kind == "gained-login" and c.new:
            details = c.new.auth_via or ""
        auth = auth_label(c.new) if c.new else ""
        if c.kind == "added" and c.new and risky(c.new):
            auth += " [bold red]![/]"
        loc = (
            f"{route.file}:{route.line}" if route and route.line else (route.file if route else "")
        )
        table.add_row(label, c.method, escape(c.path), auth, escape(details), loc)
    console.print(table)
    lost = sum(c.kind in ("lost-login", "lost-role-check") for c in changes)
    if lost:
        console.print(
            f"[bold red]{lost} endpoint(s) lost protection.[/] Check these before merging."
        )


def routes_cmd(
    path: Path = typer.Argument(Path("."), help="Project folder."),
    json_output: bool = typer.Option(False, "--json", help="Print routes as JSON."),
    public_only: bool = typer.Option(
        False, "--public", help="Only show routes that don't need a login."
    ),
    framework: str = typer.Option(None, "--framework", help="Only show routes of one framework."),
    since: str = typer.Option(
        None,
        "--since",
        help="Show what changed since this git ref (e.g. main): new routes and lost logins.",
    ),
) -> None:
    """List every endpoint in a FastAPI, Flask or Django project and whether it needs a login."""
    root = path.resolve()
    if not root.is_dir():
        error(f"Not a folder: {root}")
        raise typer.Exit(code=2)

    if since:
        try:
            changes = route_changes_since(root, since)
        except GitError as exc:
            error(str(exc))
            raise typer.Exit(code=2) from exc
        if json_output:
            print(json.dumps([c.model_dump() for c in changes], indent=2))
        else:
            render_changes(changes, since)
        if any(c.kind in ("lost-login", "lost-role-check") for c in changes):
            raise typer.Exit(code=1)
        return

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
