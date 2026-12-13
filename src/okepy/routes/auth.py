"""Name-based heuristics for spotting login and permission checks."""

from __future__ import annotations

import re

# Names that usually mean "the caller must be logged in / authorized".
AUTH_NAME = re.compile(
    r"(?i)(current_?user|current_?active|get_?user|authenticat|auth|token|jwt|login|logged_?in|api_?key|"
    r"verify|require|permission|superuser|admin|staff|role|scope|bearer|oauth|principal|identity|protected|"
    r"is_?owner|signed_?in)"
)
# Names that match the words above but are not auth (a DB session, settings, ...).
NOT_AUTH = re.compile(
    r"(?i)(^get_?db$|db_?session|^get_?session$|settings|config|pagination|^allow_?any$|form_?data$|request_?form$|^require_(post|get|safe|http_methods)$|optional)"
)
ROLE_NAME = re.compile(r"(?i)(superuser|admin|staff|role|permission|scope|owner|is_?admin)")

# Path segments that are public on purpose.
PUBLIC_BY_DESIGN = re.compile(
    r"(?i)(^|/|_|-)(login|logout|signin|sign-in|signup|sign-up|register|token|refresh|password|recover|reset|"
    r"forgot|verify|confirm|activate|webhooks?|health|healthz|ping|status|callback|oauth|otp|magic|docs|"
    r"openapi|csrf|ready|readiness|live|liveness|metrics|auth)(/|$|_|-|\.|\{)"
)
ADMIN_PATH = re.compile(r"(?i)(^|/)(admin|superuser|internal|staff|manage)(/|$|-)")


def is_auth_name(name: str) -> bool:
    last = name.split(".")[-1]
    return bool(AUTH_NAME.search(last)) and not NOT_AUTH.search(last)


def is_role_name(name: str) -> bool:
    return bool(ROLE_NAME.search(name.split(".")[-1]))


def public_by_design(path: str) -> bool:
    return bool(PUBLIC_BY_DESIGN.search(path))


def is_admin_path(path: str) -> bool:
    return bool(ADMIN_PATH.search(path))


SIGNUP_HANDLER = re.compile(r"(?i)(register|registration|sign_?up|create_?account)")
SIGNUP_PATH = re.compile(r"(?i)/(users|accounts|members|customers)(/create)?/?$")


def looks_like_signup(path: str, methods: list[str], handler: str) -> bool:
    """A public endpoint that creates accounts: public on purpose, but worth a second look."""
    if SIGNUP_HANDLER.search(handler.split(".")[-1]):
        return True
    return methods == ["POST"] and bool(SIGNUP_PATH.search(path))
