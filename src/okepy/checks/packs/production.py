"""Production config pack: settings that are fine on a laptop and dangerous in production."""

from __future__ import annotations

import ast
import re
from pathlib import Path

from okepy.checks.base import Check, CheckContext, register
from okepy.checks.models import Finding, Severity
from okepy.checks.pyast import (
    UNKNOWN,
    assignments,
    calls,
    dotted,
    env_default,
    is_env_lookup,
    kwarg,
    literal,
    parse,
)

DEV_SETTINGS = re.compile(
    r"(?i)(^|[/_.])(local|dev|develop|development|test|tests|testing|ci)(\.py$|[/_.])"
)
PROD_SETTINGS = re.compile(r"(?i)(prod|production|live)")
TEST_FILE = re.compile(r"(?i)(^|/)(tests?|testing)/|(^|/)(test_[^/]*|[^/]*_test|conftest)\.py$")


def _is_django_settings(rel_path: str, text: str) -> bool:
    name = Path(rel_path).name
    in_settings = "settings" in rel_path.split("/")[:-1] or name.startswith("settings")
    return in_settings and ("INSTALLED_APPS" in text or "ALLOWED_HOSTS" in text or "DEBUG" in text)


def _f(
    rule: str, title: str, sev: Severity, why: str, fix: str, file: str, line: int | None
) -> Finding:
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
                    "DEBUG is on"
                    + ("" if literal(node) is True else " by default when the env var is missing"),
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
        if bad is not None and (
            bad.startswith("django-insecure") or len(bad) < 32 or not is_env_lookup(node)
        ):
            out.append(
                _f(
                    "config/django-secret-key",
                    "SECRET_KEY is hardcoded"
                    if value is not UNKNOWN
                    else "SECRET_KEY falls back to a hardcoded value",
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


def _cors_finding(rel_path: str, line: int, creds: bool, what: str) -> Finding:
    return _f(
        "config/cors-allow-all",
        f"{what} allows every origin" + (" with credentials" if creds else ""),
        Severity.HIGH if creds else Severity.MEDIUM,
        "Any website can call your API from a visitor's browser"
        + (" and act as that logged-in user." if creds else "."),
        'Pass the exact frontend URLs (e.g. from an ALLOWED_ORIGINS env var) instead of "*".',
        rel_path,
        line,
    )


def _is_wildcard(node: ast.AST | None) -> bool:
    value = literal(node)
    return value == "*" or (isinstance(value, (list, tuple, set)) and "*" in value)


def app_code_findings(rel_path: str, tree: ast.Module) -> list[Finding]:
    """FastAPI / Starlette / Flask app setup problems."""
    out: list[Finding] = []
    for call in calls(tree):
        func = dotted(call.func)
        last = func.split(".")[-1]

        # FastAPI / Starlette: app.add_middleware(CORSMiddleware, ...) or Middleware(CORSMiddleware, ...)
        if any(dotted(a).endswith("CORSMiddleware") for a in call.args) or last == "CORSMiddleware":
            regex = literal(kwarg(call, "allow_origin_regex"))
            if _is_wildcard(kwarg(call, "allow_origins")) or regex in (".*", "^.*$", ".+"):
                creds = literal(kwarg(call, "allow_credentials")) is True
                out.append(_cors_finding(rel_path, call.lineno, creds, "CORSMiddleware"))

        # Flask-CORS: CORS(app) defaults to every origin
        elif last == "CORS" and call.args:
            origins = kwarg(call, "origins")
            resources = kwarg(call, "resources")
            if (origins is None and resources is None) or _is_wildcard(origins):
                creds = literal(kwarg(call, "supports_credentials")) is True
                out.append(_cors_finding(rel_path, call.lineno, creds, "Flask-CORS"))

        # Flask app.run(debug=True) / FastAPI(debug=True)
        elif (
            last == "run" and literal(kwarg(call, "debug")) is True and func != "uvicorn.run"
        ) or (last == "FastAPI" and literal(kwarg(call, "debug")) is True):
            out.append(
                _f(
                    "config/app-debug-on",
                    f"`{func}(debug=True)`",
                    Severity.MEDIUM,
                    "Debug mode shows stack traces and, in Flask, an interactive console that runs any code it's given.",
                    'Read it from the environment, e.g. `debug=os.environ.get("APP_DEBUG") == "1"`.',
                    rel_path,
                    call.lineno,
                )
            )

    for stmt in ast.walk(tree):
        if not isinstance(stmt, ast.Assign) or len(stmt.targets) != 1:
            continue
        target = stmt.targets[0]
        key = ""
        if isinstance(target, ast.Attribute):
            key = target.attr  # app.secret_key / app.debug
        elif isinstance(target, ast.Subscript) and dotted(target.value).endswith("config"):
            key = str(literal(target.slice))  # app.config["SECRET_KEY"]
        value = literal(stmt.value)
        if key.lower() == "debug" and value is True:
            out.append(
                _f(
                    "config/app-debug-on",
                    "Flask debug mode is turned on in code",
                    Severity.HIGH,
                    "The Werkzeug debugger lets anyone who sees an error page run code on your server.",
                    "Remove it and use `FLASK_DEBUG=1` only on your machine.",
                    rel_path,
                    stmt.lineno,
                )
            )
        elif key.lower() == "secret_key" and (
            isinstance(value, str) or isinstance(env_default(stmt.value), str)
        ):
            out.append(
                _f(
                    "config/flask-secret-key",
                    "Flask SECRET_KEY is hardcoded"
                    if isinstance(value, str)
                    else "Flask SECRET_KEY falls back to a hardcoded value",
                    Severity.HIGH,
                    "Anyone who knows the key can forge session cookies and log in as any user.",
                    'Use `app.config["SECRET_KEY"] = os.environ["SECRET_KEY"]` with no fallback.',
                    rel_path,
                    stmt.lineno,
                )
            )
    return out


@register
class ProductionConfigCheck(Check):
    name = "production-config"
    description = (
        "Debug mode, weak secret keys, open CORS and other settings that aren't safe in production."
    )

    def run(self, ctx: CheckContext) -> list[Finding]:
        findings: list[Finding] = []
        settings: list[tuple[str, str]] = []
        for path in ctx.python_files():
            rel_path = ctx.rel(path)
            text = ctx.text(path) or ""
            if TEST_FILE.search(rel_path):
                continue
            if _is_django_settings(rel_path, text):
                if not DEV_SETTINGS.search(rel_path):
                    settings.append((rel_path, text))
                continue
            if any(k in text for k in ("CORS", "debug", "secret_key", "SECRET_KEY")):
                tree = parse(text)
                if tree is not None:
                    findings.extend(app_code_findings(rel_path, tree))
        for rel_path, text in settings:
            findings.extend(django_settings_findings(rel_path, text))
        return findings
