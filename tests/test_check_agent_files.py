"""Tests for the agent files pack."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from okepy.checks import CheckContext
from okepy.checks.packs.agent_files import AgentFilesCheck

TOKEN = "ghp_" + "Zx9Qw8Er7Ty6Ui5Op4As3Df2Gh1Jk0Lz9Xc8"


def _repo(path: Path) -> None:
    subprocess.run(["git", "init", "-q", str(path)], check=True)


def _commit_all(path: Path) -> None:
    subprocess.run(["git", "-C", str(path), "add", "-A", "-f"], check=True)


def rules(path: Path) -> set[str]:
    return {f.rule for f in AgentFilesCheck().run(CheckContext(root=path))}


def test_committed_env_file(tmp_path: Path):
    _repo(tmp_path)
    (tmp_path / ".env").write_text("STRIPE_SECRET_KEY=sk_9f8Kq2LmZx71pQ\nDEBUG=1\n")
    (tmp_path / ".env.example").write_text("STRIPE_SECRET_KEY=\n")
    _commit_all(tmp_path)
    found = AgentFilesCheck().run(CheckContext(root=tmp_path))
    assert [(f.rule, f.severity.value) for f in found] == [
        ("secrets/env-file-committed", "critical")
    ]
    assert "STRIPE_SECRET_KEY" in found[0].title


def test_committed_env_with_placeholders_is_low(tmp_path: Path):
    _repo(tmp_path)
    (tmp_path / ".env").write_text(
        "SECRET_KEY=changethis\nPOSTGRES_PASSWORD=postgres\nAPI_URL=http://x\n"
    )
    _commit_all(tmp_path)
    found = AgentFilesCheck().run(CheckContext(root=tmp_path))
    assert [(f.rule, f.severity.value) for f in found] == [("secrets/env-file-committed", "low")]


def test_env_not_ignored_outside_git(tmp_path: Path):
    (tmp_path / ".env").write_text("SECRET=1\n")
    assert "secrets/env-not-ignored" in rules(tmp_path)
    (tmp_path / ".gitignore").write_text(".env\n")
    assert "secrets/env-not-ignored" not in rules(tmp_path)


def test_mcp_config_with_literal_token(tmp_path: Path):
    cfg = {"mcpServers": {"github": {"command": "x", "env": {"GITHUB_TOKEN": TOKEN}}}}
    (tmp_path / ".mcp.json").write_text(json.dumps(cfg))
    assert "agents/mcp-config-secret" in rules(tmp_path)


def test_mcp_config_with_env_reference_is_fine(tmp_path: Path):
    cfg = {"mcpServers": {"github": {"env": {"GITHUB_TOKEN": "${GITHUB_TOKEN}"}}}}
    (tmp_path / ".mcp.json").write_text(json.dumps(cfg))
    assert rules(tmp_path) == set()


def test_local_settings_and_transcripts_committed(tmp_path: Path):
    _repo(tmp_path)
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude" / "settings.local.json").write_text("{}")
    (tmp_path / ".specstory" / "history").mkdir(parents=True)
    (tmp_path / ".specstory" / "history" / "chat.md").write_text("hi")
    _commit_all(tmp_path)
    assert {"agents/local-settings-committed", "agents/transcript-committed"} <= rules(tmp_path)
