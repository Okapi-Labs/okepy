"""Suppressing findings: inline `okepy: ignore` comments and `[tool.okepy] ignore` rules."""

from __future__ import annotations

import re
from pathlib import Path

from okepy.checks.files import read_text
from okepy.checks.models import Finding
from okepy.inspector.parsers import parse_pyproject

INLINE = re.compile(r"okepy:\s*ignore(?:\[([^\]]*)\])?", re.IGNORECASE)


def rule_matches(rule: str, pattern: str) -> bool:
    """`secrets` matches `secrets/aws-access-key`; a full id matches only itself."""
    pattern = pattern.strip()
    return bool(pattern) and (rule == pattern or rule.startswith(pattern.rstrip("/*") + "/"))


def inline_ignored(finding: Finding, line_text: str) -> bool:
    m = INLINE.search(line_text)
    if not m:
        return False
    if m.group(1) is None:
        return True  # bare `# okepy: ignore` silences everything on the line
    return any(rule_matches(finding.rule, p) for p in m.group(1).split(","))


def configured_ignores(root: Path) -> list[str]:
    cfg = parse_pyproject(root).get("tool", {}).get("okepy", {})
    return [str(r) for r in cfg.get("ignore", [])]


def apply_ignores(findings: list[Finding], root: Path) -> list[Finding]:
    """Drop findings silenced by config or by a comment on their line."""
    patterns = configured_ignores(root)
    lines_cache: dict[str, list[str]] = {}
    kept: list[Finding] = []
    for f in findings:
        if any(rule_matches(f.rule, p) for p in patterns):
            continue
        if f.file and f.line:
            if f.file not in lines_cache:
                lines_cache[f.file] = (read_text(root / f.file) or "").splitlines()
            lines = lines_cache[f.file]
            if f.line <= len(lines) and inline_ignored(f, lines[f.line - 1]):
                continue
            above = lines[f.line - 2].strip() if 2 <= f.line <= len(lines) + 1 else ""
            if above.startswith(("#", "//")) and inline_ignored(f, above):
                continue  # a comment on its own line covers the next line
        kept.append(f)
    return kept
