"""Tests for the routes check pack."""

from __future__ import annotations

from pathlib import Path

from okepy.checks import CheckContext
from okepy.checks.packs.routes import RoutesCheck
from okepy.checks.runner import run_checks

APP = (
    "from fastapi import FastAPI, Depends\n"
    "app = FastAPI()\n"
    "def get_current_user(): ...\n"
    "def get_current_admin(): ...\n"
    "@app.post('/orders')\n"
    "def create_order(): ...\n"
    "@app.delete('/admin/users/{id}')\n"
    "def delete_user(id: int): ...\n"
    "@app.get('/admin/stats')\n"
    "def stats(user = Depends(get_current_user)): ...\n"
    "@app.get('/admin/ok')\n"
    "def ok(user = Depends(get_current_admin)): ...\n"
    "@app.post('/webhooks/stripe')\n"
    "def stripe_hook(): ...\n"
    "@app.get('/items')\n"
    "def items(): ...\n"
)


def test_route_findings(tmp_path: Path):
    (tmp_path / "main.py").write_text(APP)
    found = {
        (f.rule, f.severity.value, f.line) for f in RoutesCheck().run(CheckContext(root=tmp_path))
    }
    assert found == {
        ("routes/public-write", "high", 5),
        ("routes/public-admin", "critical", 7),
        ("routes/admin-without-role-check", "medium", 9),
    }


def test_opt_out_comment(tmp_path: Path):
    code = APP.replace(
        "@app.post('/orders')", "# okepy: ignore[routes/public-write]\n@app.post('/orders')"
    )
    (tmp_path / "main.py").write_text(code)
    rules = {f.rule for f in run_checks(tmp_path, offline=True, only=["routes"]).findings}
    assert "routes/public-write" not in rules and "routes/public-admin" in rules


def test_signup_endpoints(tmp_path: Path):
    (tmp_path / "main.py").write_text(
        "from fastapi import FastAPI\napp = FastAPI()\n"
        "@app.post('/users')\ndef register(): ...\n"
        "@app.post('/api/accounts')\ndef create_account_record(): ...\n"
        "@app.post('/api/members')\ndef add_member(): ...\n"
        "@app.post('/api/users/{id}/update')\ndef update_user(id: int): ...\n"
    )
    found = {
        (f.rule, f.severity.value, f.line) for f in RoutesCheck().run(CheckContext(root=tmp_path))
    }
    assert found == {
        ("routes/public-signup", "low", 7),
        ("routes/public-write", "high", 9),
    }
