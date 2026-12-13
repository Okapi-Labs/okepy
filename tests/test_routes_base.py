"""Tests for the route heuristics and the module index."""

from __future__ import annotations

from pathlib import Path

from okepy.routes.auth import is_admin_path, is_auth_name, is_role_name, public_by_design
from okepy.routes.modules import ModuleIndex


def test_auth_names():
    for name in (
        "get_current_user",
        "CurrentUser",
        "login_required",
        "jwt_required",
        "IsAuthenticated",
        "deps.get_current_active_superuser",
        "verify_api_key",
        "oauth2_scheme",
    ):
        assert is_auth_name(name), name
    for name in ("get_db", "SessionDep", "get_settings", "AllowAny", "paginate"):
        assert not is_auth_name(name), name
    assert is_role_name("get_current_active_superuser") and not is_role_name("get_current_user")


def test_paths():
    assert public_by_design("/api/v1/login/access-token")
    assert public_by_design("/webhooks/stripe")
    assert public_by_design("/health")
    assert not public_by_design("/api/items/{id}")
    assert not public_by_design("/api/tokenizer-settings")
    assert is_admin_path("/admin/users") and not is_admin_path("/administrators-guide")


def _w(root: Path, rel: str, text: str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


def test_module_index_resolves_imports(tmp_path: Path):
    _w(tmp_path, "backend/app/__init__.py", "")
    _w(tmp_path, "backend/app/api/__init__.py", "")
    _w(tmp_path, "backend/app/api/deps.py", "def get_current_user(): ...\n")
    _w(tmp_path, "backend/app/api/routes/__init__.py", "")
    _w(tmp_path, "backend/app/api/routes/items.py", "router = 1\n")
    _w(
        tmp_path,
        "backend/app/api/main.py",
        "from app.api.routes import items\nfrom app.api import deps\nfrom .deps import get_current_user as gcu\n",
    )
    _w(tmp_path, "backend/tests/test_x.py", "x = 1\n")
    index = ModuleIndex(tmp_path)
    assert "backend.tests.test_x" not in index.modules
    main = index.find("app.api.main")
    assert main is not None and main.name == "backend.app.api.main"

    mod, attr = index.resolve(main, "items.router")
    assert (mod.name, attr) == ("backend.app.api.routes.items", "router")
    mod, attr = index.resolve(main, "deps.get_current_user")
    assert (mod.rel, attr) == ("backend/app/api/deps.py", "get_current_user")
    mod, attr = index.resolve(main, "gcu")
    assert attr == "get_current_user"
    owner, node = index.definition(main, "gcu")
    assert node.name == "get_current_user"


def test_join_paths():
    from okepy.routes.common import join_paths

    assert join_paths("/api/users/", "") == "/api/users/"
    assert join_paths("/items", "/") == "/items/"
    assert join_paths("", "/health") == "/health"
    assert join_paths("api/", "v1/", "x") == "/api/v1/x"
    assert join_paths("", "") == "/"
