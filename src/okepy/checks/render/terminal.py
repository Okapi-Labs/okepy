"""Human-friendly terminal output for a check report."""

from __future__ import annotations

from rich.console import Console
from rich.markup import escape
from rich.panel import Panel

from okepy.checks.models import Severity
from okepy.checks.runner import Report

SEV_STYLE = {
    Severity.CRITICAL: "bold white on red",
    Severity.HIGH: "bold red",
    Severity.MEDIUM: "yellow",
    Severity.LOW: "dim",
}
VERDICT = {
    "ship": ("green", "✔ Ready to ship", "No serious problems found."),
    "review": (
        "yellow",
        "! Review before shipping",
        "Nothing critical, but some problems are worth fixing.",
    ),
    "block": ("red", "✗ Don't ship yet", "Fix the critical and high findings first."),
}


def render(report: Report, console: Console, verbose: bool = False) -> None:
    scope = f" · changes since [bold]{escape(report.since)}[/]" if report.since else ""
    console.print(
        f"[bold]okepy check[/] · {escape(report.project)} · {escape(report.framework)}{scope}"
    )
    console.print()

    for f in report.findings:
        if f.severity == Severity.LOW and not verbose:
            continue
        label = f" {f.severity.value.upper()} "
        console.print(
            f"[{SEV_STYLE[f.severity]}]{label}[/] [bold]{escape(f.title)}[/]  [dim]{escape(f.location)}[/]"
        )
        console.print(f"   [dim]why[/]  {escape(f.why)}")
        console.print(f"   [dim]fix[/]  {escape(f.fix)}")
        console.print(f"   [dim]rule {f.rule}[/]")
        console.print()

    hidden_low = 0 if verbose else report.count(Severity.LOW)
    color, headline, detail = VERDICT[report.verdict]
    counts = (
        " · ".join(f"{report.count(s)} {s.value}" for s in Severity if report.count(s))
        or "no findings"
    )
    body = f"[bold {color}]{headline}[/]  score [bold]{report.score}/100[/]\n{detail}\n[dim]{counts}[/]"
    if hidden_low:
        body += f"\n[dim]{hidden_low} low-severity finding(s) hidden, use --verbose to see them.[/]"
    if report.offline:
        body += "\n[dim]Offline: dependencies were not checked against PyPI.[/]"
    console.print(Panel(body, border_style=color, expand=False))

    for name, err in report.errors.items():
        console.print(f"[yellow]! The {escape(name)} check crashed: {escape(err)}[/]")

    if report.findings:
        console.print(
            "[dim]Tip: run `okepy check --fix-prompt` to hand these fixes to your AI agent.[/]"
        )
