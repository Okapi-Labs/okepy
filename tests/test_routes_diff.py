"""Tests for route diffs."""

from __future__ import annotations

import subprocess
from pathlib import Path

from okepy.routes.diff import route_changes_since

BASE = (
    "from fastapi import FastAPI, Depends\n"
    "app = FastAPI()\n"
    "def get_current_user(): ...\n"
    "def get_current_admin(): ...\n"
    "@app.delete('/items/{id}')\n"
    "def delete_item(id: int, user = Depends(get_current_user)): ...\n"
    "@app.get('/admin/stats')\n"
    "def stats(user = Depends(get_current_admin)): ...\n"
    "@app.get('/old')\n"
    "def old(): ...\n"
)


def sh(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


def test_route_changes_since(tmp_path: Path):
    sh(tmp_path, "init", "-q")
    sh(tmp_path, "config", "user.email", "t@example.com")
    sh(tmp_path, "config", "user.name", "t")
    app = tmp_path / "api"
    app.mkdir()
    (app / "main.py").write_text(BASE)
    sh(tmp_path, "add", "-A")
    sh(tmp_path, "commit", "-qm", "base")

    changed = (
        BASE.replace(
            "def delete_item(id: int, user = Depends(get_current_user))", "def delete_item(id: int)"
        )
        .replace("Depends(get_current_admin)", "Depends(get_current_user)")
        .replace("@app.get('/old')\ndef old(): ...\n", "@app.post('/new')\ndef new(): ...\n")
    )
    (app / "main.py").write_text(changed)

    changes = [(c.kind, c.method, c.path) for c in route_changes_since(app, "HEAD")]
    assert changes == [
        ("lost-login", "DELETE", "/items/{id}"),
        ("lost-role-check", "GET", "/admin/stats"),
        ("added", "POST", "/new"),
        ("removed", "GET", "/old"),
    ]


def test_cli_routes_since(tmp_path: Path):
    from typer.testing import CliRunner

    from okepy.cli.app import app

    sh(tmp_path, "init", "-q")
    sh(tmp_path, "config", "user.email", "t@example.com")
    sh(tmp_path, "config", "user.name", "t")
    (tmp_path / "main.py").write_text(BASE)
    sh(tmp_path, "add", "-A")
    sh(tmp_path, "commit", "-qm", "base")
    runner = CliRunner()
    assert (
        "No route changes"
        in runner.invoke(app, ["routes", str(tmp_path), "--since", "HEAD"]).output
    )

    (tmp_path / "main.py").write_text(BASE.replace(", user = Depends(get_current_user)", ""))
    result = runner.invoke(app, ["routes", str(tmp_path), "--since", "HEAD"])
    assert result.exit_code == 1
    assert "lost login" in result.output and "1 endpoint(s) lost protection" in result.output
