"""Routes pack: endpoints that anyone on the internet can call."""

from __future__ import annotations

from collections import defaultdict

from okepy.checks.base import Check, CheckContext, register
from okepy.checks.models import Finding, Severity
from okepy.routes import Route, extract_routes
from okepy.routes.auth import SIGNUP_HANDLER, is_admin_path, looks_like_signup, public_by_design
from okepy.routes.diff import RouteChange, route_changes_since
from okepy.routes.modules import ModuleIndex

FIX_LOGIN = {
    "FastAPI": "Add a login dependency to it, e.g. a `current_user: CurrentUser` parameter or "
    "`dependencies=[Depends(get_current_user)]`.",
    "Flask": "Add your login decorator to it (e.g. `@login_required` or `@jwt_required()`).",
    "Django": "Set `permission_classes = [IsAuthenticated]` on the view (or use `@login_required` / "
    "`LoginRequiredMixin` for plain Django views). Better still, make IsAuthenticated the DRF default.",
}
FIX_ROLE = {
    "FastAPI": "Depend on an admin-only dependency (e.g. `get_current_active_superuser`) instead of any logged-in user.",
    "Flask": "Add a role check (e.g. `@roles_required('admin')` or a check on `current_user.is_admin`).",
    "Django": "Use `IsAdminUser` / a permission class, or `@staff_member_required` / `PermissionRequiredMixin`.",
}
OPT_OUT = "If it's public on purpose, add `# okepy: ignore[{rule}]` above it."


def _endpoints(routes: list[Route]) -> str:
    shown = [f"{','.join(r.methods)} {r.path}" for r in routes[:3]]
    return "; ".join(shown) + (f" (+{len(routes) - 3} more)" if len(routes) > 3 else "")


def route_findings(routes: list[Route]) -> list[Finding]:
    groups: dict[tuple[str, str, int | None, str], list[Route]] = defaultdict(list)
    for r in routes:
        if r.auth == "public" and not public_by_design(r.path):
            if is_admin_path(r.path):
                groups[("routes/public-admin", r.file, r.line, r.framework)].append(r)
            elif looks_like_signup(r.path, r.methods, r.handler):
                if not SIGNUP_HANDLER.search(r.handler.split(".")[-1]):
                    groups[("routes/public-signup", r.file, r.line, r.framework)].append(r)
            elif r.writes or (r.csrf_exempt and r.methods == ["ANY"]):
                groups[("routes/public-write", r.file, r.line, r.framework)].append(r)
        elif r.auth == "required" and is_admin_path(r.path) and not r.role_check:
            groups[("routes/admin-without-role-check", r.file, r.line, r.framework)].append(r)

    findings: list[Finding] = []
    for (rule, file, line, framework), rs in groups.items():
        eps = _endpoints(rs)
        if rule == "routes/public-admin":
            findings.append(
                Finding(
                    rule=rule,
                    title=f"Admin endpoint without a login: {eps}",
                    severity=Severity.CRITICAL,
                    why="Anyone who finds this URL can use it with admin powers.",
                    fix=f"{FIX_LOGIN.get(framework, FIX_LOGIN['FastAPI'])} Then add an admin-only check. "
                    + OPT_OUT.format(rule=rule),
                    file=file,
                    line=line,
                )
            )
        elif rule == "routes/public-write":
            findings.append(
                Finding(
                    rule=rule,
                    title=f"Endpoint changes data without a login: {eps}",
                    severity=Severity.HIGH,
                    why="Anyone on the internet can call it. Agents often forget auth on the endpoints they add.",
                    fix=f"{FIX_LOGIN.get(framework, FIX_LOGIN['FastAPI'])} "
                    + OPT_OUT.format(rule=rule),
                    file=file,
                    line=line,
                )
            )
        elif rule == "routes/public-signup":
            findings.append(
                Finding(
                    rule=rule,
                    title=f"Public endpoint that creates accounts: {eps}",
                    severity=Severity.LOW,
                    why="Sign-up has to be public, but it's where bots and privilege bugs show up "
                    "(e.g. a request body that sets is_admin).",
                    fix="Make sure the input schema only accepts safe fields (no role/is_staff/is_superuser), "
                    "and rate-limit it. " + OPT_OUT.format(rule=rule),
                    file=file,
                    line=line,
                )
            )
        else:
            findings.append(
                Finding(
                    rule=rule,
                    title=f"Admin endpoint checks login but not role: {eps}",
                    severity=Severity.MEDIUM,
                    why="Any logged-in user, not just admins, can use it.",
                    fix=FIX_ROLE.get(framework, FIX_ROLE["FastAPI"])
                    + " "
                    + OPT_OUT.format(rule=rule),
                    file=file,
                    line=line,
                )
            )
    return findings


def change_findings(changes: list[RouteChange]) -> list[Finding]:
    out: list[Finding] = []
    for c in changes:
        if c.kind not in ("lost-login", "lost-role-check") or c.new is None or c.old is None:
            continue
        lost_login = c.kind == "lost-login"
        out.append(
            Finding(
                rule="routes/lost-login" if lost_login else "routes/lost-role-check",
                title=(
                    f"`{c.method} {c.path}` no longer requires a login"
                    if lost_login
                    else f"`{c.method} {c.path}` no longer checks for an admin role"
                ),
                severity=Severity.CRITICAL if lost_login else Severity.HIGH,
                why=(
                    f"It was protected by {c.old.auth_via} before these changes. Agents sometimes remove or "
                    "rename auth while refactoring."
                ),
                fix=f"Restore the protection ({c.old.auth_via}) unless removing it was intended.",
                file=c.new.file,
                line=c.new.line,
                from_diff=True,
            )
        )
    return out


@register
class RoutesCheck(Check):
    name = "routes"
    description = "Endpoints that change data or look like admin routes but don't require a login."

    def run(self, ctx: CheckContext) -> list[Finding]:
        index = ModuleIndex(ctx.root, files=ctx.files())
        findings = route_findings(extract_routes(ctx.root, index=index))
        if ctx.since:
            findings += change_findings(route_changes_since(ctx.root, ctx.since))
        return findings
