"""Routes pack: endpoints that anyone on the internet can call."""

from __future__ import annotations

from collections import defaultdict

from okepy.checks.base import Check, CheckContext, register
from okepy.checks.models import Finding, Severity
from okepy.routes import Route, extract_routes
from okepy.routes.auth import is_admin_path, public_by_design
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


@register
class RoutesCheck(Check):
    name = "routes"
    description = "Endpoints that change data or look like admin routes but don't require a login."

    def run(self, ctx: CheckContext) -> list[Finding]:
        index = ModuleIndex(ctx.root, files=ctx.files())
        return route_findings(extract_routes(ctx.root, index=index))
