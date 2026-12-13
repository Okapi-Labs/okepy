"""Tests for FastAPI route extraction."""

from __future__ import annotations

from pathlib import Path

from okepy.routes import extract_routes


def _w(root: Path, rel: str, text: str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


def table(root: Path) -> dict[tuple[str, str], tuple[str, bool]]:
    return {(",".join(r.methods), r.path): (r.auth, r.role_check) for r in extract_routes(root)}


def make_project(root: Path) -> None:
    _w(root, "app/__init__.py", "")
    _w(
        root,
        "app/deps.py",
        "from typing import Annotated\n"
        "from fastapi import Depends, Security\n"
        "from fastapi.security import OAuth2PasswordBearer, APIKeyHeader\n"
        "scheme = OAuth2PasswordBearer(tokenUrl='/login')\n"
        "api_key_header = APIKeyHeader(name='X-Key')\n"
        "def get_db(): ...\n"
        "def fetch_principal(token: str = Depends(scheme)): ...\n"  # auth only via its own dependency
        "def must_be_admin(p = Depends(fetch_principal)): ...\n"
        "Principal = Annotated[dict, Depends(fetch_principal)]\n"
        "DB = Annotated[object, Depends(get_db)]\n",
    )
    _w(
        root,
        "app/routes/items.py",
        "from fastapi import APIRouter, Depends\n"
        "from app.deps import Principal, DB, must_be_admin\n"
        "router = APIRouter(prefix='/items')\n"
        "@router.get('/')\n"
        "def list_items(db: DB): ...\n"
        "@router.post('/')\n"
        "def create_item(db: DB, user: Principal): ...\n"
        "@router.delete('/{id}', dependencies=[Depends(must_be_admin)])\n"
        "async def delete_item(id: int): ...\n"
        "@router.api_route('/bulk', methods=['PUT', 'PATCH'])\n"
        "def bulk(db: DB): ...\n",
    )
    _w(
        root,
        "app/routes/admin.py",
        "from fastapi import APIRouter, Security\n"
        "from app import deps\n"
        "router = APIRouter(prefix='/admin', dependencies=[Security(deps.must_be_admin)])\n"
        "@router.post('/reindex')\n"
        "def reindex(): ...\n",
    )
    _w(
        root,
        "app/main.py",
        "from fastapi import FastAPI, Depends\n"
        "from app.routes import items, admin as admin_routes\n"
        "from app.deps import api_key_header\n"
        "class Settings:\n    API_PREFIX: str = '/api/v1'\n"
        "settings = Settings()\n"
        "app = FastAPI()\n"
        "app.include_router(items.router, prefix=settings.API_PREFIX)\n"
        "app.include_router(admin_routes.router, prefix='/api/v1', dependencies=[Depends(api_key_header)])\n"
        "@app.get('/health')\n"
        "def health(): ...\n",
    )


def test_fastapi_routes(tmp_path: Path):
    make_project(tmp_path)
    assert table(tmp_path) == {
        ("GET", "/api/v1/items/"): ("public", False),
        ("POST", "/api/v1/items/"): ("required", False),
        ("DELETE", "/api/v1/items/{id}"): ("required", True),
        ("PUT,PATCH", "/api/v1/items/bulk"): ("public", False),
        ("POST", "/api/v1/admin/reindex"): ("required", True),
        ("GET", "/health"): ("public", False),
    }


def test_route_details(tmp_path: Path):
    make_project(tmp_path)
    route = next(
        r for r in extract_routes(tmp_path) if r.path == "/api/v1/items/" and r.methods == ["POST"]
    )
    assert route.handler == "create_item"
    assert route.file == "app/routes/items.py" and route.line == 6
    assert route.auth_via == "Depends(Principal)"
    assert route.framework == "FastAPI"


def test_optional_login_is_not_protection(tmp_path: Path):
    _w(
        tmp_path,
        "main.py",
        "from fastapi import FastAPI, Depends\n"
        "app = FastAPI()\n"
        "def get_current_user_authorizer(*, required: bool = True): ...\n"
        "@app.get('/feed')\n"
        "def feed(user = Depends(get_current_user_authorizer(required=False))): ...\n"
        "@app.post('/posts')\n"
        "def create(user = Depends(get_current_user_authorizer())): ...\n",
    )
    assert table(tmp_path) == {
        ("GET", "/feed"): ("public", False),
        ("POST", "/posts"): ("required", False),
    }
