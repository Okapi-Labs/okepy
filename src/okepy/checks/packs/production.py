"""Production config pack: settings that are fine on a laptop and dangerous in production."""

from __future__ import annotations

import ast
import re
from pathlib import Path

from okepy.checks.base import Check, CheckContext, register
from okepy.checks.models import Finding, Severity
from okepy.checks.pyast import UNKNOWN, assignments, env_default, is_env_lookup, literal, parse

DEV_SETTINGS = re.compile(r"(?i)(^|[/_.])(local|dev|develop|development|test|tests|testing|ci)(\.py$|[/_.])")
PROD_SETTINGS = re.compile(r"(?i)(prod|production|live)")


def _is_django_settings(rel_path: str, text: str) -> bool:
    name = Path(rel_path).name
    in_settings = "settings" in rel_path.split("/")[:-1] or name.startswith("settings")
    return in_settings and ("INSTALLED_APPS" in text or "ALLOWED_HOSTS" in text or "DEBUG" in text)


def _f(rule: str, title: str, sev: Severity, why: str, fix: str, file: str, line: int | None) -> Finding:
    return Finding(rule=rule, title=title, severity=sev, why=why, fix=fix, file=file, line=line)


def django_settings_findings(rel_path: str, text: str) -> list[Finding]:
    tree = parse(text)
    if tree is None:
        return []
    a = assignments(tree)
    out: list[Finding] = []
    is_prod = bool(PROD_SETTINGS.search(Path(rel_path).name))

    if "DEBUG" in a:
        node, line = a["DEBUG"]
        if literal(node) is True or env_default(node) in (True, "True", "true", "1"):
            out.append(
                _f(
                    "config/django-debug-on",
                    "DEBUG is on" + ("" if literal(node) is True else " by default when the env var is missing"),
                    Severity.HIGH,
                    "Debug pages show your settings, environment and source code to anyone who triggers an error.",
                    'Use `DEBUG = os.environ.get("DJANGO_DEBUG", "") == "1"` so production defaults to off.',
                    rel_path,
                    line,
                )
            )

    if "SECRET_KEY" in a:
        node, line = a["SECRET_KEY"]
        value = literal(node)
        fallback = env_default(node)
        bad = value if isinstance(value, str) else fallback if isinstance(fallback, str) else None
        if bad is not None and (bad.startswith("django-insecure") or len(bad) < 32 or not is_env_lookup(node)):
            out.append(
                _f(
                    "config/django-secret-key",
                    "SECRET_KEY is hardcoded" if value is not UNKNOWN else "SECRET_KEY falls back to a hardcoded value",
                    Severity.HIGH,
                    "Anyone who knows the key can forge sessions, password-reset links and signed cookies.",
                    'Use `SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]` with no fallback, so a missing key fails loudly.',
                    rel_path,
                    line,
                )
            )

    if "ALLOWED_HOSTS" in a:
        node, line = a["ALLOWED_HOSTS"]
        value = literal(node)
        if isinstance(value, (list, tuple)) and "*" in value:
            out.append(
                _f(
                    "config/django-allowed-hosts-any",
                    'ALLOWED_HOSTS allows any host ("*")',
                    Severity.MEDIUM,
                    "This enables Host-header attacks such as poisoned password-reset links.",
                    "List your real domains, e.g. read them from an env var: "
                    '`ALLOWED_HOSTS = os.environ.get("ALLOWED_HOSTS", "").split(",")`.',
                    rel_path,
                    line,
                )
            )

    cors_all = None
    for name in ("CORS_ALLOW_ALL_ORIGINS", "CORS_ORIGIN_ALLOW_ALL"):
        if name in a and literal(a[name][0]) is True:
            cors_all = a[name][1]
    if cors_all:
        creds = "CORS_ALLOW_CREDENTIALS" in a and literal(a["CORS_ALLOW_CREDENTIALS"][0]) is True
        out.append(
            _f(
                "config/cors-allow-all",
                "CORS allows every origin" + (" with credentials" if creds else ""),
                Severity.HIGH if creds else Severity.MEDIUM,
                "Any website can call your API from a visitor's browser"
                + (" and act as that logged-in user." if creds else "."),
                "Set `CORS_ALLOWED_ORIGINS` to the exact frontend URLs instead.",
                rel_path,
                cors_all,
            )
        )

    if "REST_FRAMEWORK" in a:
        node, line = a["REST_FRAMEWORK"]
        src = ast.unparse(node)
        if "AllowAny" in src:
            out.append(
                _f(
                    "config/drf-allow-any-default",
                    "Django REST Framework allows anonymous access by default",
                    Severity.HIGH,
                    "Every API view without its own permission_classes is public, including ones an agent adds later.",
                    "Set `DEFAULT_PERMISSION_CLASSES` to `IsAuthenticated` and opt specific views out with `AllowAny`.",
                    rel_path,
                    line,
                )
            )
        elif "DEFAULT_PERMISSION_CLASSES" not in src and not DEV_SETTINGS.search(rel_path):
            out.append(
                _f(
                    "config/drf-no-default-permission",
                    "Django REST Framework has no default permission (it falls back to AllowAny)",
                    Severity.MEDIUM,
                    "Any new API view is public unless someone remembers to protect it.",
                    'Add `"DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"]` to REST_FRAMEWORK.',
                    rel_path,
                    line,
                )
            )

    if is_prod:
        missing = [n for n in ("SESSION_COOKIE_SECURE", "CSRF_COOKIE_SECURE") if n not in a]
        if missing:
            out.append(
                _f(
                    "config/django-insecure-cookies",
                    f"Production settings don't set {', '.join(missing)}",
                    Severity.MEDIUM,
                    "Session and CSRF cookies can be sent over plain HTTP and stolen on shared networks.",
                    "Set `SESSION_COOKIE_SECURE = True`, `CSRF_COOKIE_SECURE = True` and `SECURE_SSL_REDIRECT = True` "
                    "in production settings.",
                    rel_path,
                    None,
                )
            )
    return out


@register
class ProductionConfigCheck(Check):
    name = "production-config"
    description = "Debug mode, weak secret keys, open CORS and other settings that aren't safe in production."

    def run(self, ctx: CheckContext) -> list[Finding]:
        findings: list[Finding] = []
        settings: list[tuple[str, str]] = []
        for path in ctx.python_files():
            rel_path = ctx.rel(path)
            text = ctx.text(path) or ""
            if _is_django_settings(rel_path, text) and not DEV_SETTINGS.search(rel_path):
                settings.append((rel_path, text))
        for rel_path, text in settings:
            findings.extend(django_settings_findings(rel_path, text))
        return findings
