"""Tests for Django production config checks."""

from __future__ import annotations

from pathlib import Path

from okepy.checks import CheckContext
from okepy.checks.packs.production import ProductionConfigCheck

AGENT_STYLE = """
from pathlib import Path
SECRET_KEY = "django-insecure-abc123"
DEBUG = True
ALLOWED_HOSTS = ["*"]
INSTALLED_APPS = ["rest_framework", "corsheaders"]
CORS_ALLOW_ALL_ORIGINS = True
CORS_ALLOW_CREDENTIALS = True
REST_FRAMEWORK = {"DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"]}
"""

GOOD = """
import os
SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
DEBUG = os.environ.get("DJANGO_DEBUG", "") == "1"
ALLOWED_HOSTS = os.environ.get("ALLOWED_HOSTS", "").split(",")
INSTALLED_APPS = ["rest_framework"]
CORS_ALLOWED_ORIGINS = ["https://app.example.com"]
REST_FRAMEWORK = {"DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"]}
"""


def rules(root: Path) -> dict[str, str]:
    return {f.rule: f.severity.value for f in ProductionConfigCheck().run(CheckContext(root=root))}


def _write(root: Path, rel: str, text: str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


def test_agent_style_settings_are_flagged(tmp_path: Path):
    _write(tmp_path, "config/settings.py", AGENT_STYLE)
    assert rules(tmp_path) == {
        "config/django-debug-on": "high",
        "config/django-secret-key": "high",
        "config/django-allowed-hosts-any": "medium",
        "config/cors-allow-all": "high",
        "config/drf-allow-any-default": "high",
    }


def test_good_settings_are_clean(tmp_path: Path):
    _write(tmp_path, "config/settings.py", GOOD)
    assert rules(tmp_path) == {}


def test_env_fallbacks_are_caught(tmp_path: Path):
    _write(
        tmp_path,
        "config/settings.py",
        'import os\nINSTALLED_APPS=[]\nDEBUG = os.getenv("DEBUG", True)\nSECRET_KEY = os.getenv("SECRET_KEY", "dev")\n',
    )
    assert set(rules(tmp_path)) == {"config/django-debug-on", "config/django-secret-key"}


def test_local_settings_are_skipped_and_prod_needs_secure_cookies(tmp_path: Path):
    _write(tmp_path, "config/settings/local.py", "DEBUG = True\nINSTALLED_APPS=[]\n")
    _write(
        tmp_path,
        "config/settings/production.py",
        "import os\nDEBUG = False\nALLOWED_HOSTS=['api.x.com']\n",
    )
    assert rules(tmp_path) == {"config/django-insecure-cookies": "medium"}


def test_drf_without_default_permission(tmp_path: Path):
    _write(tmp_path, "settings.py", 'INSTALLED_APPS=[]\nREST_FRAMEWORK = {"PAGE_SIZE": 20}\n')
    assert rules(tmp_path) == {"config/drf-no-default-permission": "medium"}
