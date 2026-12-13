"""Agent files pack: .env files and AI-agent config/logs that leak secrets."""

from __future__ import annotations

import json
import re
from pathlib import Path

from okepy.checks.base import Check, CheckContext, register
from okepy.checks.models import Finding, Severity
from okepy.checks.packs.secrets import DEFAULT_PASSWORDS, entropy, looks_like_placeholder

ENV_FILE = re.compile(r"^\.env(\.[A-Za-z0-9_-]+)?$")
ENV_EXAMPLE = re.compile(r"(?i)\.(example|sample|template|dist|defaults?)$")

# Local-only agent settings that are meant to stay on one machine.
LOCAL_AGENT_SETTINGS = {
    ".claude/settings.local.json",
    ".cursor/settings.local.json",
}
MCP_CONFIGS = {
    ".mcp.json",
    ".cursor/mcp.json",
    ".vscode/mcp.json",
    ".gemini/settings.json",
    ".claude/settings.json",
    ".claude/settings.local.json",
    "claude_desktop_config.json",
}
TRANSCRIPT = re.compile(
    r"(^|/)(\.specstory/history/|\.aider\.chat\.history\.md$|\.aider\.input\.history$|\.claude/projects/|"
    r"\.claude/.*\.jsonl$|\.cursor/chats?/|\.codex/sessions/)"
)
SECRETY_KEY = re.compile(r"(?i)(key|token|secret|password|pat|auth|credential)")


def real_env_secrets(text: str) -> list[str]:
    """Names of secret-looking variables in a .env file that hold real-looking values."""
    names: list[str] = []
    for line in text.splitlines():
        line = line.strip().removeprefix("export ").strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = (part.strip() for part in line.split("=", 1))
        value = value.split(" #", 1)[0].strip().strip("'\"")
        if not SECRETY_KEY.search(key) or len(value) < 8:
            continue
        if (
            looks_like_placeholder(value)
            or value.lower() in DEFAULT_PASSWORDS
            or value.startswith("$")
        ):
            continue
        if entropy(value) >= 2.5:
            names.append(key)
    return names


def _env_findings(ctx: CheckContext) -> list[Finding]:
    findings: list[Finding] = []
    tracked = ctx.tracked()
    env_files = [
        p for p in ctx.files() if ENV_FILE.match(p.name) and not ENV_EXAMPLE.search(p.name)
    ]

    for path in env_files:
        rel_path = ctx.rel(path)
        if tracked is not None and rel_path in tracked:
            real = real_env_secrets(ctx.text(path) or "")
            if not real:
                findings.append(
                    Finding(
                        rule="secrets/env-file-committed",
                        title=f"`{rel_path}` is committed to git (placeholder values only)",
                        severity=Severity.LOW,
                        why="It's safe today, but the next real key someone puts in it will be committed too.",
                        fix=f"Rename it to `{rel_path}.example`, untrack `{rel_path}` and add `.env*` (with `!.env.example`) to .gitignore.",
                        file=rel_path,
                    )
                )
                continue
            shown = ", ".join(real[:4]) + (" …" if len(real) > 4 else "")
            findings.append(
                Finding(
                    rule="secrets/env-file-committed",
                    title=f"`{rel_path}` is committed to git with real-looking secrets ({shown})",
                    severity=Severity.CRITICAL,
                    why="Every value in it is now in the repo history, readable by anyone who can clone it.",
                    fix=(
                        f"Run `git rm --cached {rel_path}`, add `.env*` (with `!.env.example`) to .gitignore, "
                        "and rotate every secret that was in the file."
                    ),
                    file=rel_path,
                )
            )
        elif tracked is None and not _gitignore_mentions_env(ctx.root):
            findings.append(
                Finding(
                    rule="secrets/env-not-ignored",
                    title=f"`{rel_path}` exists but .gitignore doesn't exclude it",
                    severity=Severity.HIGH,
                    why="The next `git add .` (often run by an agent) will commit your secrets.",
                    fix="Add `.env*` and `!.env.example` to .gitignore.",
                    file=rel_path,
                )
            )
    return findings


def _gitignore_mentions_env(root: Path) -> bool:
    gi = root / ".gitignore"
    if not gi.is_file():
        return False
    lines = [ln.strip() for ln in gi.read_text(encoding="utf-8", errors="replace").splitlines()]
    return any(ln in {".env", ".env*", "*.env", ".env.*", "/.env"} for ln in lines)


def _mcp_secrets(data: object, trail: str = "") -> list[str]:
    """Return dotted paths of literal secret values inside MCP/agent config JSON."""
    hits: list[str] = []
    if isinstance(data, dict):
        for k, v in data.items():
            path = f"{trail}.{k}" if trail else str(k)
            if isinstance(v, str) and SECRETY_KEY.search(str(k)):
                value = v.removeprefix("Bearer ").strip()
                if (
                    len(value) >= 12
                    and not looks_like_placeholder(value)
                    and not value.startswith(("$", "${", "env:"))
                    and entropy(value) >= 3.0
                ):
                    hits.append(path)
            else:
                hits.extend(_mcp_secrets(v, path))
    elif isinstance(data, list):
        for i, v in enumerate(data):
            hits.extend(_mcp_secrets(v, f"{trail}[{i}]"))
    return hits


def _agent_findings(ctx: CheckContext) -> list[Finding]:
    findings: list[Finding] = []
    tracked = ctx.tracked()

    for path in ctx.files():
        rel_path = ctx.rel(path)
        is_tracked = tracked is None or rel_path in tracked

        if rel_path in LOCAL_AGENT_SETTINGS and tracked is not None and rel_path in tracked:
            findings.append(
                Finding(
                    rule="agents/local-settings-committed",
                    title=f"Local agent settings `{rel_path}` are committed",
                    severity=Severity.HIGH,
                    why="This file is for one machine. It often holds allowed commands with tokens, env values and private paths.",
                    fix=f"Run `git rm --cached {rel_path}`, add it to .gitignore, and rotate any token it contained.",
                    file=rel_path,
                )
            )

        if rel_path in MCP_CONFIGS or path.name == "claude_desktop_config.json":
            text = ctx.text(path)
            try:
                data = json.loads(text or "")
            except ValueError:
                data = None
            for key_path in _mcp_secrets(data):
                findings.append(
                    Finding(
                        rule="agents/mcp-config-secret",
                        title=f"Literal secret in agent config `{rel_path}` at `{key_path}`",
                        severity=Severity.HIGH if is_tracked else Severity.MEDIUM,
                        why="Agent and MCP config files get committed and shared, and the token gives full access to that service.",
                        fix='Replace the value with an env reference (e.g. "${GITHUB_TOKEN}") and set the variable in your shell, then rotate the token.',
                        file=rel_path,
                    )
                )

        if TRANSCRIPT.search(rel_path) and is_tracked and tracked is not None:
            findings.append(
                Finding(
                    rule="agents/transcript-committed",
                    title=f"AI agent chat log `{rel_path}` is committed",
                    severity=Severity.MEDIUM,
                    why="Agent logs record files and command output the agent saw, including .env contents and tokens.",
                    fix="Remove it from git (`git rm --cached`), add the folder to .gitignore, and check it for secrets.",
                    file=rel_path,
                )
            )
    return findings


@register
class AgentFilesCheck(Check):
    name = "agent-files"
    description = ".env files and AI agent configs or logs that leak secrets."

    def run(self, ctx: CheckContext) -> list[Finding]:
        return _env_findings(ctx) + _agent_findings(ctx)
