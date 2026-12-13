"""Django and Django REST Framework route extraction."""

from __future__ import annotations

import ast
import re

from okepy.checks.pyast import dotted, literal
from okepy.routes.auth import is_auth_name, is_role_name
from okepy.routes.common import call_name, decorator_names, join_paths, kw
from okepy.routes.models import Route
from okepy.routes.modules import Module, ModuleIndex

HTTP = ["get", "post", "put", "patch", "delete"]
SAFE = {"GET", "HEAD", "OPTIONS"}
GENERIC_METHODS: dict[str, list[str]] = {
    "ListAPIView": ["GET"],
    "CreateAPIView": ["POST"],
    "RetrieveAPIView": ["GET"],
    "UpdateAPIView": ["PUT", "PATCH"],
    "DestroyAPIView": ["DELETE"],
    "ListCreateAPIView": ["GET", "POST"],
    "RetrieveUpdateAPIView": ["GET", "PUT", "PATCH"],
    "RetrieveDestroyAPIView": ["GET", "DELETE"],
    "RetrieveUpdateDestroyAPIView": ["GET", "PUT", "PATCH", "DELETE"],
    "TemplateView": ["GET"],
    "ListView": ["GET"],
    "DetailView": ["GET"],
    "RedirectView": ["GET"],
    "FormView": ["GET", "POST"],
    "CreateView": ["GET", "POST"],
    "UpdateView": ["GET", "POST"],
    "DeleteView": ["GET", "POST"],
    "LoginView": ["GET", "POST"],
    "LogoutView": ["POST"],
}
# ViewSet action -> (detail?, method)
ACTIONS = {
    "list": (False, "GET"),
    "create": (False, "POST"),
    "retrieve": (True, "GET"),
    "update": (True, "PUT"),
    "partial_update": (True, "PATCH"),
    "destroy": (True, "DELETE"),
}
MIXIN_ACTIONS = {
    "ListModelMixin": ["list"],
    "CreateModelMixin": ["create"],
    "RetrieveModelMixin": ["retrieve"],
    "UpdateModelMixin": ["update", "partial_update"],
    "DestroyModelMixin": ["destroy"],
    "ModelViewSet": ["list", "create", "retrieve", "update", "partial_update", "destroy"],
    "ReadOnlyModelViewSet": ["list", "retrieve"],
}
DRF_BASE = re.compile(r"(APIView|ViewSet|ViewSetMixin)$")
METHOD_DECORATORS = {
    "require_POST": ["POST"],
    "require_GET": ["GET"],
    "require_safe": ["GET"],
}
NOT_GUARD = {
    "BaseAuthentication",
    "SessionAuthentication",
    "TokenAuthentication",
    "authentication_classes",
}


NAMED_GROUP = re.compile(r"\(\?P<(\w+)>[^()]*(?:\([^()]*\)[^()]*)*\)")


def readable_regex(pattern: str) -> str:
    """'^articles/(?P<slug>[-\\w]+)/?$' -> 'articles/<slug>/'"""
    value = NAMED_GROUP.sub(lambda m: f"<{m.group(1)}>", pattern.lstrip("^").rstrip("$"))
    return value[:-2] + "/" if value.endswith("/?") else value


class DjangoExtractor:
    def __init__(self, index: ModuleIndex) -> None:
        self.index = index
        self.routes: list[Route] = []
        self.routers: dict[tuple[str, str], list[tuple[Module, ast.Call]]] = {}
        self.root_urlconf: str | None = None
        self.drf_default: list[str] | None = None  # permission class names, None = not configured
        self.login_middleware = False

    # -- settings ------------------------------------------------------------

    def _read_settings(self) -> None:
        for mod in self.index:
            if (
                "INSTALLED_APPS" not in mod.text
                and "REST_FRAMEWORK" not in mod.text
                and "ROOT_URLCONF" not in mod.text
            ):
                continue
            for stmt in mod.tree.body:
                if not isinstance(stmt, ast.Assign) or not isinstance(stmt.targets[0], ast.Name):
                    continue
                name = stmt.targets[0].id
                if name == "ROOT_URLCONF" and isinstance(literal(stmt.value), str):
                    self.root_urlconf = literal(stmt.value)
                elif name == "REST_FRAMEWORK" and isinstance(stmt.value, ast.Dict):
                    for k, v in zip(stmt.value.keys, stmt.value.values, strict=False):
                        if literal(k) == "DEFAULT_PERMISSION_CLASSES":
                            value = literal(v)
                            if isinstance(value, (list, tuple)):
                                self.drf_default = [str(x).split(".")[-1] for x in value]
                elif name == "MIDDLEWARE" and "LoginRequiredMiddleware" in ast.unparse(stmt.value):
                    self.login_middleware = True

    # -- routers -------------------------------------------------------------

    def _collect_routers(self) -> None:
        for mod in self.index:
            if "register" not in mod.text:
                continue
            for node in ast.walk(mod.tree):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "register"
                ):
                    owner = node.func.value
                    if len(node.args) >= 2:
                        key = self._router_key(mod, owner)
                        if key:
                            self.routers.setdefault(key, []).append((mod, node))

    def _router_key(self, mod: Module, expr: ast.AST) -> tuple[str, str] | None:
        name = dotted(expr)
        if not name:
            return None
        found = self.index.resolve(mod, name)
        if found and found[1]:
            stmt = found[0].defs.get(found[1])
            if "Router" in call_name(getattr(stmt, "value", None)):
                return (found[0].name, found[1])
        return None

    # -- url walking -----------------------------------------------------------

    def _url_modules(self) -> list[Module]:
        mods = [m for m in self.index if "urlpatterns" in m.text]
        if self.root_urlconf:
            root = self.index.find(self.root_urlconf)
            if root:
                return [root]
        included: set[str] = set()
        for m in mods:
            for node in ast.walk(m.tree):
                if (
                    isinstance(node, ast.Call)
                    and call_name(node).split(".")[-1] == "include"
                    and node.args
                ):
                    target = node.args[0]
                    if isinstance(target, ast.Tuple) and target.elts:
                        target = target.elts[0]
                    value = literal(target)
                    if isinstance(value, str):
                        found = self.index.find(value)
                        if found:
                            included.add(found.name)
        return [m for m in mods if m.name not in included]

    def _patterns(self, mod: Module) -> list[ast.AST]:
        """Expressions that make up a module's urlpatterns."""
        exprs: list[ast.AST] = []
        for node in ast.walk(mod.tree):
            if (
                isinstance(node, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == "urlpatterns" for t in node.targets)
                or (
                    isinstance(node, ast.AugAssign)
                    and isinstance(node.target, ast.Name)
                    and node.target.id == "urlpatterns"
                )
            ):
                exprs.append(node.value)
            elif (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and dotted(node.func.value) == "urlpatterns"
                and node.func.attr in ("append", "extend", "insert")
                and node.args
            ):
                exprs.append(
                    node.args[-1] if node.func.attr != "append" else ast.List(elts=[node.args[0]])
                )
        return exprs

    def walk(self, mod: Module, expr: ast.AST, prefix: str, depth: int = 0) -> None:
        if depth > 12:
            return
        if isinstance(expr, (ast.List, ast.Tuple)):
            for item in expr.elts:
                self.walk(mod, item, prefix, depth + 1)
        elif isinstance(expr, ast.BinOp):
            self.walk(mod, expr.left, prefix, depth + 1)
            self.walk(mod, expr.right, prefix, depth + 1)
        elif isinstance(expr, ast.Attribute) and expr.attr == "urls":
            key = self._router_key(mod, expr.value)
            if key:
                self._router_routes(key, prefix)
        elif isinstance(expr, ast.Name):
            found = self.index.definition(mod, expr.id)
            if found and isinstance(found[1], ast.Assign) and expr.id != "urlpatterns":
                self.walk(found[0], found[1].value, prefix, depth + 1)
        elif isinstance(expr, ast.Call):
            fname = call_name(expr).split(".")[-1]
            if fname in ("path", "re_path", "url") and len(expr.args) >= 2:
                self._entry(mod, expr, prefix, depth)
            elif fname == "format_suffix_patterns" and expr.args:
                self.walk(mod, expr.args[0], prefix, depth + 1)

    def _route_text(self, call: ast.Call) -> str:
        value = literal(call.args[0])
        if not isinstance(value, str):
            return "{?}"
        if call_name(call).split(".")[-1] != "path":
            value = readable_regex(value)
        return value

    def _entry(self, mod: Module, call: ast.Call, prefix: str, depth: int) -> None:
        path = (
            join_paths(prefix, self._route_text(call)) if prefix or self._route_text(call) else "/"
        )
        view = call.args[1]
        vname = call_name(view).split(".")[-1]
        if vname == "include" and view.args:
            target = view.args[0]
            if isinstance(target, ast.Tuple) and target.elts:
                target = target.elts[0]
            value = literal(target)
            if isinstance(value, str):
                sub = self.index.find(value)
                if sub:
                    for e in self._patterns(sub):
                        self.walk(sub, e, path, depth + 1)
            elif isinstance(target, (ast.Name, ast.Attribute)) and not (
                isinstance(target, ast.Attribute) and target.attr == "urls"
            ):
                found = self.index.resolve(mod, dotted(target))
                if found and found[1] is None:  # include(some_module)
                    for e in self._patterns(found[0]):
                        self.walk(found[0], e, path, depth + 1)
                else:
                    self.walk(mod, target, path, depth + 1)
            else:
                self.walk(mod, target, path, depth + 1)
            return
        if dotted(view).endswith("site.urls"):
            self.routes.append(
                Route(
                    methods=["ANY"],
                    path=join_paths(path, "*"),
                    handler="django.contrib.admin",
                    file=mod.rel,
                    line=call.lineno,
                    framework="Django",
                    auth="required",
                    auth_via="Django admin (staff only)",
                    role_check=True,
                )
            )
            return
        if (
            isinstance(view, ast.Call)
            and isinstance(view.func, ast.Attribute)
            and view.func.attr == "as_view"
        ):
            mapping = literal(view.args[0]) if view.args else None
            self._class_route(
                mod, view.func.value, path, call, mapping if isinstance(mapping, dict) else None
            )
            return
        self._function_route(mod, view, path, call)

    # -- views -----------------------------------------------------------------

    def _class_chain(
        self, mod: Module, cls: ast.ClassDef, depth: int = 0
    ) -> list[tuple[Module, ast.ClassDef | str]]:
        """The class and its bases: project classes as nodes, library classes as names."""
        chain: list[tuple[Module, ast.ClassDef | str]] = [(mod, cls)]
        if depth > 5:
            return chain
        for base in cls.bases:
            name = dotted(base)
            found = self.index.definition(mod, name) if name else None
            if found and isinstance(found[1], ast.ClassDef) and found[1] is not cls:
                chain += self._class_chain(found[0], found[1], depth + 1)
            elif name:
                chain.append((mod, name.split(".")[-1]))
        return chain

    def _class_auth(
        self, chain, methods: list[str]
    ) -> list[tuple[list[str], str, str | None, bool]]:
        """Split methods by auth: [(methods, auth, via, role)]."""
        names = [c if isinstance(c, str) else c.name for _, c in chain]
        perms: list[str] | None = None
        guard: str | None = None
        for _, c in chain:
            if isinstance(c, str):
                if (
                    guard is None
                    and c not in NOT_GUARD
                    and (c.endswith("Mixin") and is_auth_name(c))
                ):
                    guard = c
                continue
            for stmt in c.body:
                target = value = None
                if isinstance(stmt, ast.Assign) and isinstance(stmt.targets[0], ast.Name):
                    target, value = stmt.targets[0].id, stmt.value
                elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                    target, value = stmt.target.id, stmt.value
                if (
                    target == "permission_classes"
                    and perms is None
                    and isinstance(value, (ast.List, ast.Tuple))
                ):
                    perms = [dotted(e).split(".")[-1] for e in value.elts]
            for d in c.decorator_list:
                if (
                    isinstance(d, ast.Call)
                    and dotted(d.func).endswith("method_decorator")
                    and d.args
                ):
                    inner = dotted(d.args[0].func if isinstance(d.args[0], ast.Call) else d.args[0])
                    if guard is None and is_auth_name(inner):
                        guard = inner
        is_drf = any(DRF_BASE.search(n) for n in names)
        if perms is not None:
            return self._perm_split(perms, methods, "permission_classes")
        if guard:
            return [(methods, "required", guard, is_role_name(guard))]
        if is_drf:
            return self._drf_default(methods)
        if self.login_middleware:
            return [(methods, "required", "LoginRequiredMiddleware", False)]
        return [(methods, "public", None, False)]

    def _perm_split(self, perms: list[str], methods: list[str], source: str):
        real = [p for p in perms if p != "AllowAny"]
        if not real:
            return [
                (methods, "public", f"{source}: AllowAny" if perms else f"{source} = []", False)
            ]
        via = f"{source}: {', '.join(real)}"
        role = any(is_role_name(p) or "Permission" in p for p in real)
        if all(p.endswith("OrReadOnly") for p in real):
            safe = [m for m in methods if m in SAFE]
            unsafe = [m for m in methods if m not in SAFE]
            out = []
            if safe:
                out.append((safe, "public", f"{via} (read-only is public)", False))
            if unsafe:
                out.append((unsafe, "required", via, role))
            return out
        return [(methods, "required", via, role)]

    def _drf_default(self, methods: list[str]):
        if self.drf_default is None:
            return [(methods, "public", "DRF default (AllowAny)", False)]
        return self._perm_split(self.drf_default, methods, "DRF DEFAULT_PERMISSION_CLASSES")

    def _class_methods(self, chain) -> list[str]:
        methods: list[str] = []
        for _, c in chain:
            if isinstance(c, str):
                methods += GENERIC_METHODS.get(c, [])
            else:
                methods += [
                    s.name.upper()
                    for s in c.body
                    if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef)) and s.name in HTTP
                ]
        ordered = [m for m in ("GET", "POST", "PUT", "PATCH", "DELETE") if m in methods]
        return ordered or ["ANY"]

    def _emit(
        self, groups, path: str, handler: str, file: str, line: int | None, csrf: bool = False
    ) -> None:
        for methods, auth, via, role in groups:
            self.routes.append(
                Route(
                    methods=methods,
                    path=path,
                    handler=handler,
                    file=file,
                    line=line,
                    framework="Django",
                    auth=auth,
                    auth_via=via,
                    role_check=role,
                    csrf_exempt=csrf,
                )
            )

    def _class_route(
        self, mod: Module, expr: ast.AST, path: str, call: ast.Call, mapping: dict | None
    ) -> None:
        found = self.index.definition(mod, dotted(expr))
        if not found or not isinstance(found[1], ast.ClassDef):
            self._emit(
                [(["ANY"], "unknown", None, False)], path, dotted(expr), mod.rel, call.lineno
            )
            return
        owner, cls = found
        chain = self._class_chain(owner, cls)
        # ViewSet.as_view({"get": "list", ...}) maps methods explicitly.
        methods = [str(k).upper() for k in mapping] if mapping else self._class_methods(chain)
        self._emit(self._class_auth(chain, methods), path, cls.name, owner.rel, cls.lineno)

    def _function_route(self, mod: Module, expr: ast.AST, path: str, call: ast.Call) -> None:
        found = self.index.definition(mod, dotted(expr))
        if not found or not isinstance(found[1], (ast.FunctionDef, ast.AsyncFunctionDef)):
            self._emit(
                [(["ANY"], "unknown", None, False)], path, dotted(expr) or "?", mod.rel, call.lineno
            )
            return
        owner, func = found
        decorators = decorator_names(func)
        last = [d.split(".")[-1] for d in decorators]
        methods = ["ANY"]
        is_drf = False
        perms: list[str] | None = None
        for dec in func.decorator_list:
            name = dotted(dec.func if isinstance(dec, ast.Call) else dec).split(".")[-1]
            if name in METHOD_DECORATORS:
                methods = METHOD_DECORATORS[name]
            elif (
                isinstance(dec, ast.Call)
                and name in ("require_http_methods", "api_view")
                and dec.args
            ):
                value = literal(dec.args[0])
                if isinstance(value, (list, tuple)):
                    methods = [str(m).upper() for m in value]
                is_drf = is_drf or name == "api_view"
            elif name == "api_view":
                is_drf, methods = True, ["GET"]
            elif (
                isinstance(dec, ast.Call)
                and name == "permission_classes"
                and dec.args
                and isinstance(dec.args[0], (ast.List, ast.Tuple))
            ):
                perms = [dotted(e).split(".")[-1] for e in dec.args[0].elts]
        csrf = "csrf_exempt" in last
        if perms is not None:
            groups = self._perm_split(perms, methods, "@permission_classes")
        elif "login_not_required" in last:
            groups = [(methods, "public", "@login_not_required", False)]
        else:
            guard = next(
                (
                    d
                    for d in decorators
                    if is_auth_name(d) and d.split(".")[-1] not in ("api_view", "csrf_exempt")
                ),
                None,
            )
            if guard:
                groups = [(methods, "required", f"@{guard}", is_role_name(guard))]
            elif is_drf:
                groups = self._drf_default(methods)
            elif self.login_middleware:
                groups = [(methods, "required", "LoginRequiredMiddleware", False)]
            else:
                groups = [(methods, "public", None, False)]
        self._emit(groups, path, func.name, owner.rel, func.lineno, csrf)

    def _router_routes(self, key: tuple[str, str], prefix: str) -> None:
        for mod, reg in self.routers.get(key, []):
            route_prefix = literal(reg.args[0])
            base = join_paths(
                prefix, str(route_prefix).strip("^$") if isinstance(route_prefix, str) else "{?}"
            )
            found = self.index.definition(mod, dotted(reg.args[1]))
            if not found or not isinstance(found[1], ast.ClassDef):
                self._emit(
                    [(["ANY"], "unknown", None, False)],
                    base + "/",
                    dotted(reg.args[1]),
                    mod.rel,
                    reg.lineno,
                )
                continue
            owner, cls = found
            chain = self._class_chain(owner, cls)
            actions: list[str] = []
            extra: list[tuple[str, list[str], ast.AST]] = []
            for _, c in chain:
                if isinstance(c, str):
                    actions += MIXIN_ACTIONS.get(c, [])
                    continue
                for stmt in c.body:
                    if not isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        continue
                    if stmt.name in ACTIONS:
                        actions.append(stmt.name)
                    for d in stmt.decorator_list:
                        if isinstance(d, ast.Call) and dotted(d.func).split(".")[-1] == "action":
                            detail = literal(kw(d, "detail")) is True
                            ms = literal(kw(d, "methods"))
                            ms = (
                                [m.upper() for m in ms]
                                if isinstance(ms, (list, tuple))
                                else ["GET"]
                            )
                            url_path = literal(kw(d, "url_path"))
                            url_path = url_path if isinstance(url_path, str) else stmt.name
                            sub = join_paths(base, "{pk}" if detail else "", str(url_path)) + "/"
                            extra.append((sub, ms, stmt))
            list_methods = sorted({ACTIONS[a][1] for a in actions if not ACTIONS[a][0]}, key=_order)
            detail_methods = sorted({ACTIONS[a][1] for a in actions if ACTIONS[a][0]}, key=_order)
            for sub, ms in (
                (base + "/", list_methods),
                (join_paths(base, "{pk}") + "/", detail_methods),
            ):
                if ms:
                    self._emit(self._class_auth(chain, ms), sub, cls.name, owner.rel, cls.lineno)
            for sub, ms, stmt in extra:
                perms = None
                for d in stmt.decorator_list:
                    if isinstance(d, ast.Call) and dotted(d.func).split(".")[-1] == "action":
                        pc = kw(d, "permission_classes")
                        if isinstance(pc, (ast.List, ast.Tuple)):
                            perms = [dotted(e).split(".")[-1] for e in pc.elts]
                groups = (
                    self._perm_split(perms, ms, "@action permission_classes")
                    if perms is not None
                    else self._class_auth(chain, ms)
                )
                self._emit(groups, sub, f"{cls.name}.{stmt.name}", owner.rel, stmt.lineno)

    def extract(self) -> list[Route]:
        self._read_settings()
        self._collect_routers()
        for mod in self._url_modules():
            for expr in self._patterns(mod):
                self.walk(mod, expr, "")
        return self.routes


def _order(method: str) -> int:
    return ["GET", "POST", "PUT", "PATCH", "DELETE"].index(method) if method in HTTP_UPPER else 9


HTTP_UPPER = {"GET", "POST", "PUT", "PATCH", "DELETE"}


def extract_django(index: ModuleIndex) -> list[Route]:
    return DjangoExtractor(index).extract()
