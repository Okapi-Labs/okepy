"""Dependency trust pack: hallucinated, brand-new and unpinned packages."""

from __future__ import annotations

from okepy.checks.base import Check, CheckContext, register
from okepy.checks.deps import Dependency, find_dependencies, has_lockfile, normalize
from okepy.checks.models import Finding, Severity
from okepy.checks.pypi import PackageInfo, PyPIClient
from okepy.checks.typosquat import lookalike_of
from okepy.inspector.parsers import parse_pyproject

NEW_PACKAGE_DAYS = 30


def allowed_packages(ctx: CheckContext) -> set[str]:
    """Names listed in [tool.okepy] allow-packages (e.g. packages from a private index)."""
    cfg = parse_pyproject(ctx.root).get("tool", {}).get("okepy", {})
    return {normalize(str(n)) for n in cfg.get("allow-packages", [])}


def trust_findings(dep: Dependency, info: PackageInfo) -> list[Finding]:
    """Findings for one dependency, given what PyPI says about it."""
    if not info.exists:
        target = lookalike_of(dep.name)
        hint = f"Did you mean `{target}`? " if target else ""
        return [
            Finding(
                rule="deps/not-on-pypi",
                title=f"`{dep.raw}` does not exist on PyPI",
                severity=Severity.CRITICAL,
                why=(
                    "AI agents often invent package names. Attackers register those names with malware "
                    "(slopsquatting), and pip runs a package's code during install."
                ),
                fix=(
                    f"Do not install `{dep.raw}`. {hint}Find the real package that provides this feature and use it instead. "
                    "If it comes from a private index, add it to `[tool.okepy] allow-packages`."
                ),
                file=dep.file,
                line=dep.line,
            )
        ]
    age = info.age_days
    if age is not None and age < NEW_PACKAGE_DAYS:
        return [
            Finding(
                rule="deps/brand-new-package",
                title=f"`{dep.raw}` was first published {age} day(s) ago",
                severity=Severity.HIGH,
                why="Very new packages have no track record, and malicious look-alikes are usually only days old.",
                fix=(
                    f"Check `{dep.raw}` on pypi.org: who publishes it, and whether a link to its source repo exists. "
                    "Prefer an established package unless you know this one."
                ),
                file=dep.file,
                line=dep.line,
            )
        ]
    return []


@register
class DependencyTrustCheck(Check):
    name = "dependencies"
    description = "Packages that don't exist, are brand new, or aren't pinned."

    def __init__(self, client: PyPIClient | None = None) -> None:
        self.client = client

    def run(self, ctx: CheckContext) -> list[Finding]:
        deps = find_dependencies(ctx.root)
        findings: list[Finding] = []
        if not deps:
            return findings

        allowed = allowed_packages(ctx)
        for dep in deps:
            target = None if dep.name in allowed else lookalike_of(dep.name)
            if target:
                findings.append(
                    Finding(
                        rule="deps/typosquat",
                        title=f"`{dep.raw}` looks like a misspelling of `{target}`",
                        severity=Severity.HIGH,
                        why="Look-alike names are a common way to ship malware, and agents mistype package names too.",
                        fix=f"If you meant `{target}`, replace it. If `{dep.raw}` is intentional, add it to `[tool.okepy] allow-packages`.",
                        file=dep.file,
                        line=dep.line,
                    )
                )

        if not ctx.offline:
            to_check = [d for d in deps if d.name not in allowed]
            infos = (self.client or PyPIClient()).lookup_many([d.name for d in to_check])
            for dep in to_check:
                info = infos.get(dep.name)
                if info is not None:
                    findings.extend(trust_findings(dep, info))

        if not has_lockfile(ctx.root):
            by_file: dict[str, list[Dependency]] = {}
            for dep in deps:
                if not dep.pinned:
                    by_file.setdefault(dep.file, []).append(dep)
            for file, unpinned in by_file.items():
                names = ", ".join(d.raw for d in unpinned[:5]) + (" …" if len(unpinned) > 5 else "")
                findings.append(
                    Finding(
                        rule="deps/unpinned",
                        title=f"{len(unpinned)} unpinned dependencies and no lockfile ({names})",
                        severity=Severity.LOW,
                        why="Each install can pull a different version, so a bad release reaches production without anyone noticing.",
                        fix="Commit a lockfile (`uv lock` or `poetry lock`), or pin exact versions with `==`.",
                        file=file,
                    )
                )
        return findings
