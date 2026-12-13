"""Secrets pack: API keys, tokens and passwords written into the code."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path

from okepy.checks.base import Check, CheckContext, register
from okepy.checks.models import Finding, Severity


@dataclass(frozen=True)
class TokenPattern:
    rule: str
    label: str
    regex: re.Pattern[str]
    severity: Severity = Severity.CRITICAL


TOKEN_PATTERNS: list[TokenPattern] = [
    TokenPattern(
        "secrets/aws-access-key", "AWS access key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")
    ),
    TokenPattern(
        "secrets/github-token",
        "GitHub token",
        re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{60,})\b"),
    ),
    TokenPattern(
        "secrets/anthropic-key", "Anthropic API key", re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{30,}")
    ),
    TokenPattern(
        "secrets/openai-key",
        "OpenAI API key",
        re.compile(r"\bsk-(?:proj-|svcacct-)?(?!ant-)[A-Za-z0-9_\-]{32,}"),
    ),
    TokenPattern(
        "secrets/stripe-live-key",
        "Stripe live secret key",
        re.compile(r"\b[rs]k_live_[A-Za-z0-9]{20,}"),
    ),
    TokenPattern(
        "secrets/slack-token", "Slack token", re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}")
    ),
    TokenPattern(
        "secrets/google-api-key",
        "Google API key",
        re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"),
        Severity.HIGH,
    ),
    TokenPattern(
        "secrets/private-key",
        "Private key",
        re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----"),
    ),
    TokenPattern(
        "secrets/supabase-service-key",
        "Supabase service-role JWT",
        re.compile(
            r"\beyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]*c2VydmljZV9yb2xl[A-Za-z0-9_\-]*\.[A-Za-z0-9_\-]+"
        ),
    ),
]

# postgres://user:password@host  (password must not look like a variable or placeholder)
DB_URL = re.compile(
    r"\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis|amqp)://[^\s:/@\"']+:([^\s@\"'$<{]+)@[^\s\"']+"
)

# SECRET_KEY = "...", api_key: "...", password='...'
ASSIGNMENT = re.compile(
    r"""(?ix)
    \b([a-z0-9_]*(?:secret|password|passwd|pwd|api_?key|access_?key|auth_?token|private_?key|token)[a-z0-9_]*)
    ["']?\s*(?::|=|:=)\s*
    (?:[rbuf]{0,2})["']([^"'\s]{8,})["']
    """
)

PLACEHOLDER = re.compile(
    r"(?i)(change.?me|your[_\-]?|example|placeholder|dummy|sample|fake|test|xxx+|\*\*\*|<.+>|\$\{|\{\{|replace|insecure|not.?a.?secret|todo|redacted|\.\.\.)"
)

SKIP_SUFFIXES = {".lock", ".svg", ".min.js", ".map", ".po", ".mo"}
EXAMPLE_FILE = re.compile(r"(?i)(\.example|\.sample|\.template|\.dist|example\.|sample\.)")
TEST_PATH = re.compile(
    r"(?i)(^|/)(tests?|fixtures?|testdata)(/|$)|(^|/)test_[^/]*$|_test\.py$|conftest\.py$"
)


def mask(value: str) -> str:
    """Show only the start of a secret so the report itself never leaks it."""
    if len(value) <= 8:
        return "*" * len(value)
    return value[:4] + "…" + "*" * 4


def entropy(value: str) -> float:
    """Shannon entropy in bits per character."""
    if not value:
        return 0.0
    counts = {c: value.count(c) for c in set(value)}
    return -sum(n / len(value) * math.log2(n / len(value)) for n in counts.values())


def looks_like_placeholder(value: str) -> bool:
    return bool(PLACEHOLDER.search(value)) or len(set(value)) <= 3


def _should_skip(rel_path: str) -> bool:
    return any(rel_path.endswith(s) for s in SKIP_SUFFIXES)


def scan_text(text: str, rel_path: str) -> list[Finding]:
    """Find secrets in one file's text."""
    findings: list[Finding] = []
    is_example = bool(EXAMPLE_FILE.search(Path(rel_path).name))
    is_test = bool(TEST_PATH.search(rel_path))

    for lineno, line in enumerate(text.splitlines(), start=1):
        if len(line) > 2000:
            continue
        hit_on_line = False
        for pat in TOKEN_PATTERNS:
            m = pat.regex.search(line)
            if not m or looks_like_placeholder(m.group(0)):
                continue
            hit_on_line = True
            findings.append(
                Finding(
                    rule=pat.rule,
                    title=f"{pat.label} in the code ({mask(m.group(0))})",
                    severity=Severity.MEDIUM if is_example else pat.severity,
                    why="Anyone who can read this repo, its history or a built bundle can use this key.",
                    fix=(
                        "Revoke and rotate this key now (removing it from the file is not enough, it stays in git "
                        "history). Then load it from an environment variable and keep the real value in an "
                        "untracked .env file."
                    ),
                    file=rel_path,
                    line=lineno,
                )
            )
        if hit_on_line or is_example:
            continue

        m = DB_URL.search(line)
        if m and not looks_like_placeholder(m.group(1)):
            findings.append(
                Finding(
                    rule="secrets/database-url",
                    title="Database URL with a password in the code",
                    severity=Severity.LOW if is_test else Severity.HIGH,
                    why="The database password is readable by anyone with access to the code.",
                    fix="Read the database URL from an environment variable (e.g. DATABASE_URL) and rotate the password.",
                    file=rel_path,
                    line=lineno,
                )
            )
            continue

        m = ASSIGNMENT.search(line)
        if m and not is_test:
            name, value = m.group(1), m.group(2)
            if looks_like_placeholder(value) or entropy(value) < 3.0:
                continue
            if re.fullmatch(r"[A-Z_][A-Z0-9_]*", value) or "(" in value:
                continue  # an env var name or a call, not a literal secret
            findings.append(
                Finding(
                    rule="secrets/hardcoded-credential",
                    title=f"Hardcoded value for `{name}`",
                    severity=Severity.HIGH,
                    why="Credentials in code end up in git history, logs and screenshots, and can't be rotated per environment.",
                    fix=f"Move `{name}` to an environment variable (os.environ / pydantic-settings) and rotate the current value.",
                    file=rel_path,
                    line=lineno,
                )
            )
    return findings


@register
class SecretsCheck(Check):
    name = "secrets"
    description = "API keys, tokens and passwords written into the code."

    def run(self, ctx: CheckContext) -> list[Finding]:
        findings: list[Finding] = []
        for path in ctx.files():
            rel_path = ctx.rel(path)
            if _should_skip(rel_path):
                continue
            text = ctx.text(path)
            if text:
                findings.extend(scan_text(text, rel_path))
        return findings
