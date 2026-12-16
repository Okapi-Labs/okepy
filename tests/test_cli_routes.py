"""CLI tests for `okepy routes`."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from okepy.cli.app import app

runner = CliRunner()

APP = (
    "from fastapi import FastAPI, Depends\n"
    "app = FastAPI()\n"
    "def get_current_user(): ...\n"
    "@app.get('/me')\n"
    "def me(user = Depends(get_current_user)): ...\n"
    "@app.post('/orders')\n"
    "def create_order(): ...\n"
    "@app.post('/login')\n"
    "def login(): ...\n"
)


def test_routes_table(tmp_path: Path):
    (tmp_path / "main.py").write_text(APP)
    result = runner.invoke(app, ["routes", str(tmp_path)])
    assert result.exit_code == 0, result.output
    assert "/orders" in result.output and "/me" in result.output
    assert "3 routes" in result.output and "1 need login" in result.output
    assert "1 public route(s) accept writes" in result.output  # /orders, not /login


def test_routes_json_and_public_filter(tmp_path: Path):
    (tmp_path / "main.py").write_text(APP)
    result = runner.invoke(app, ["routes", str(tmp_path), "--json", "--public"])
    data = json.loads(result.output)
    assert sorted(r["path"] for r in data) == ["/login", "/orders"]
    assert data[0]["framework"] == "FastAPI"


def test_no_routes(tmp_path: Path):
    result = runner.invoke(app, ["routes", str(tmp_path)])
    assert "No routes found" in result.output
