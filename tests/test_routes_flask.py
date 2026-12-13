"""Tests for Flask route extraction."""

from __future__ import annotations

from pathlib import Path

from okepy.routes import extract_routes


def _w(root: Path, rel: str, text: str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


def test_flask_routes(tmp_path: Path):
    _w(
        tmp_path,
        "app/__init__.py",
        "from flask import Flask\n"
        "from flask_restful import Api\n"
        "def create_app():\n"
        "    app = Flask(__name__)\n"
        "    from app.main import bp as main_bp\n"
        "    from app.admin import admin\n"
        "    from app.api import api_bp\n"
        "    app.register_blueprint(main_bp)\n"
        "    app.register_blueprint(admin, url_prefix='/admin')\n"
        "    app.register_blueprint(api_bp, url_prefix='/api')\n"
        "    @app.route('/health')\n"
        "    def health():\n        return 'ok'\n"
        "    return app\n",
    )
    _w(
        tmp_path,
        "app/main.py",
        "from flask import Blueprint\n"
        "from flask_login import login_required\n"
        "from app.extensions import csrf\n"
        "bp = Blueprint('main', __name__)\n"
        "@bp.route('/')\n"
        "def index(): ...\n"
        "@bp.route('/posts', methods=['GET', 'POST'])\n"
        "@login_required\n"
        "def posts(): ...\n"
        "@bp.post('/hook')\n"
        "@csrf.exempt\n"
        "def hook(): ...\n",
    )
    _w(
        tmp_path,
        "app/admin.py",
        "from flask import Blueprint, abort\n"
        "from flask_login import current_user\n"
        "admin = Blueprint('admin', __name__, url_prefix='/ignored')\n"
        "@admin.before_request\n"
        "def only_admins():\n"
        "    if not current_user.is_admin:\n        abort(403)\n"
        "@admin.delete('/users/<int:id>')\n"
        "def delete_user(id): ...\n",
    )
    _w(
        tmp_path,
        "app/api.py",
        "from flask import Blueprint\n"
        "from flask_restful import Api, Resource\n"
        "from flask_jwt_extended import jwt_required\n"
        "api_bp = Blueprint('api', __name__)\n"
        "api = Api(api_bp)\n"
        "class Items(Resource):\n"
        "    def get(self): ...\n"
        "    @jwt_required()\n"
        "    def post(self): ...\n"
        "api.add_resource(Items, '/items')\n",
    )

    routes = extract_routes(tmp_path)
    got = {(",".join(r.methods), r.path): (r.auth, r.auth_via, r.role_check) for r in routes}
    assert got == {
        ("GET", "/"): ("public", None, False),
        ("GET,POST", "/posts"): ("required", "@login_required", False),
        ("POST", "/hook"): ("public", None, False),
        ("DELETE", "/admin/users/<int:id>"): ("required", "before_request only_admins", True),
        ("GET", "/health"): ("public", None, False),
        ("GET", "/api/items"): ("public", None, False),
        ("POST", "/api/items"): ("required", "@jwt_required", False),
    }
    hook = next(r for r in routes if r.path == "/hook")
    assert hook.csrf_exempt and hook.framework == "Flask" and hook.file == "app/main.py"
