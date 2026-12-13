"""Tests for FastAPI / Flask production config checks."""

from __future__ import annotations

from pathlib import Path

from okepy.checks import CheckContext
from okepy.checks.packs.production import ProductionConfigCheck


def findings(root: Path, rel: str, text: str) -> list[tuple[str, str]]:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    return sorted(
        (f.rule, f.severity.value) for f in ProductionConfigCheck().run(CheckContext(root=root))
    )


def test_fastapi_cors_wildcard_with_credentials(tmp_path: Path):
    code = (
        "from fastapi import FastAPI\nfrom fastapi.middleware.cors import CORSMiddleware\n"
        "app = FastAPI(debug=True)\n"
        'app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"])\n'
    )
    assert findings(tmp_path, "app/main.py", code) == [
        ("config/app-debug-on", "medium"),
        ("config/cors-allow-all", "high"),
    ]


def test_fastapi_cors_specific_origins_is_fine(tmp_path: Path):
    code = 'app.add_middleware(CORSMiddleware, allow_origins=["https://x.com"], allow_credentials=True)\n'
    assert findings(tmp_path, "main.py", code) == []


def test_flask_problems(tmp_path: Path):
    code = (
        "import os\nfrom flask import Flask\nfrom flask_cors import CORS\n"
        "app = Flask(__name__)\n"
        'app.config["SECRET_KEY"] = "dev"\n'
        "app.debug = True\n"
        "CORS(app, supports_credentials=True)\n"
        "if __name__ == '__main__':\n    app.run(debug=True)\n"
    )
    assert findings(tmp_path, "app.py", code) == [
        ("config/app-debug-on", "high"),
        ("config/app-debug-on", "medium"),
        ("config/cors-allow-all", "high"),
        ("config/flask-secret-key", "high"),
    ]


def test_flask_env_secret_and_scoped_cors_is_fine(tmp_path: Path):
    code = 'app.secret_key = os.environ["SECRET_KEY"]\nCORS(app, origins=["https://x.com"])\n'
    assert findings(tmp_path, "app.py", code) == []


def test_test_files_are_skipped(tmp_path: Path):
    assert findings(tmp_path, "tests/test_app.py", "app.debug = True\n") == []


def test_newer_python_syntax_still_parses():
    from okepy.checks.pyast import parse

    code = "try:\n    x = 1\nexcept ValueError, TypeError:\n    pass\napp.debug = True\n"
    tree = parse(code)
    assert tree is not None and tree.body[-1].lineno == 5
    broken = "def f(:\n    pass\nDEBUG = True\n"
    assert parse(broken) is not None
