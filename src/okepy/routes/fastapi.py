"""FastAPI / Starlette route extraction."""

from __future__ import annotations

import ast
from dataclasses import dataclass, field

from okepy.checks.pyast import dotted, literal
from okepy.routes.auth import is_auth_name, is_role_name
from okepy.routes.common import call_name, class_string_constants, join_paths, kw, path_value
from okepy.routes.models import Route
from okepy.routes.modules import Module, ModuleIndex

HTTP_METHODS = {"get", "post", "put", "patch", "delete", "head", "options"}
SECURITY_SCHEMES = {
    "OAuth2PasswordBearer",
    "OAuth2AuthorizationCodeBearer",
    "OAuth2",
    "HTTPBearer",
    "HTTPBasic",
    "HTTPDigest",
    "APIKeyHeader",
    "APIKeyCookie",
    "APIKeyQuery",
    "OpenIdConnect",
}
DEP_FUNCS = {"Depends", "Security"}

Key = tuple[str, str]  # (module name, variable)


@dataclass
class Dep:
    mod: Module
    expr: ast.AST

    @property
    def name(self) -> str:
        node = self.expr.func if isinstance(self.expr, ast.Call) else self.expr
        return dotted(node)


@dataclass
class Router:
    key: Key
    mod: Module
    prefix: ast.AST | None
    deps: list[Dep]
    is_app: bool
    parents: list[tuple[Key, ast.AST | None, list[Dep]]] = field(default_factory=list)


def _deps_from_list(mod: Module, node: ast.AST | None) -> list[Dep]:
    out: list[Dep] = []
    if isinstance(node, (ast.List, ast.Tuple)):
        for item in node.elts:
            if (
                isinstance(item, ast.Call)
                and dotted(item.func).split(".")[-1] in DEP_FUNCS
                and item.args
            ):
                out.append(Dep(mod, item.args[0]))
    return out


def _depends_arg(node: ast.AST) -> ast.AST | None:
    if isinstance(node, ast.Call) and dotted(node.func).split(".")[-1] in DEP_FUNCS:
        if node.args:
            return node.args[0]
        dep = kw(node, "dependency")
        return dep if dep is not None else ast.Constant(value=None)
    return None


def _annotated_dep(node: ast.AST | None) -> ast.AST | None:
    """Annotated[T, Depends(x)] -> x (or T for a bare Depends())."""
    if isinstance(node, ast.Subscript) and dotted(node.value).split(".")[-1] == "Annotated":
        elts = node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
        for meta in elts[1:]:
            arg = _depends_arg(meta)
            if arg is not None:
                return elts[0] if isinstance(arg, ast.Constant) and arg.value is None else arg
    return None


def _optional_call(expr: ast.AST) -> bool:
    if not isinstance(expr, ast.Call):
        return False
    for k in expr.keywords:
        value = literal(k.value)
        if k.arg in ("required", "auto_error", "strict") and value is False:
            return True
        if k.arg == "optional" and value is True:
            return True
    return False


class FastAPIExtractor:
    def __init__(self, index: ModuleIndex) -> None:
        self.index = index
        self.routers: dict[Key, Router] = {}
        self.constants = class_string_constants(index)
        self._auth_cache: dict[tuple[str, str], tuple[bool, bool]] = {}

    # -- routers -------------------------------------------------------------

    def _collect_routers(self) -> None:
        for mod in self.index:
            for name, stmt in mod.defs.items():
                value = getattr(stmt, "value", None)
                kind = call_name(value).split(".")[-1]
                if kind in ("APIRouter", "FastAPI", "Starlette"):
                    self.routers[(mod.name, name)] = Router(
                        key=(mod.name, name),
                        mod=mod,
                        prefix=kw(value, "prefix"),
                        deps=_deps_from_list(mod, kw(value, "dependencies")),
                        is_app=kind != "APIRouter",
                    )

    def router_key(self, mod: Module, expr: ast.AST) -> Key | None:
        name = dotted(expr)
        found = self.index.resolve(mod, name) if name else None
        if found and found[1] and (found[0].name, found[1]) in self.routers:
            return (found[0].name, found[1])
        return None

    def _collect_includes(self) -> None:
        for mod in self.index:
            for node in ast.walk(mod.tree):
                if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
                    continue
                if node.func.attr != "include_router" or not node.args:
                    continue
                parent = self.router_key(mod, node.func.value)
                child = self.router_key(mod, node.args[0])
                if parent and child and parent != child:
                    self.routers[child].parents.append(
                        (parent, kw(node, "prefix"), _deps_from_list(mod, kw(node, "dependencies")))
                    )

    def mounts(self, key: Key, seen: frozenset[Key] = frozenset()) -> list[tuple[str, list[Dep]]]:
        """Every (path prefix, inherited dependencies) this router is reachable under."""
        router = self.routers[key]
        own_prefix = path_value(router.prefix, self.constants)
        if not router.parents or key in seen:
            return [(own_prefix, list(router.deps))]
        out = []
        for parent, prefix, deps in router.parents:
            for pprefix, pdeps in self.mounts(parent, seen | {key}):
                out.append(
                    (
                        join_paths(pprefix, path_value(prefix, self.constants), own_prefix),
                        [*pdeps, *deps, *router.deps],
                    )
                )
        return out

    # -- auth ----------------------------------------------------------------

    def dep_is_auth(self, dep: Dep, depth: int = 0) -> tuple[bool, bool]:
        """(protects the route?, checks a role?) for one dependency."""
        name = dep.name
        if _optional_call(dep.expr):
            return (
                False,
                False,
            )  # e.g. get_current_user_authorizer(required=False): login is optional
        cache_key = (dep.mod.name, name)
        if cache_key in self._auth_cache:
            return self._auth_cache[cache_key]
        self._auth_cache[cache_key] = (False, False)  # cycle guard
        result = (is_auth_name(name), is_role_name(name))
        found = self.index.definition(dep.mod, name) if name and depth < 5 else None
        if found:
            owner, node = found
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                value = node.value
                inner = _annotated_dep(value)
                if inner is not None:  # CurrentUser = Annotated[User, Depends(get_current_user)]
                    sub = self.dep_is_auth(Dep(owner, inner), depth + 1)
                    result = (result[0] or sub[0], result[1] or sub[1])
                elif call_name(value).split(".")[-1] in SECURITY_SCHEMES:
                    result = (True, result[1])
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if not result[0]:
                    result = (
                        any(
                            self.dep_is_auth(d, depth + 1)[0] for d in self.param_deps(owner, node)
                        ),
                        result[1],
                    )
        self._auth_cache[cache_key] = result
        return result

    def param_deps(self, mod: Module, func: ast.AST) -> list[Dep]:
        out: list[Dep] = []
        args = func.args
        params = [*args.posonlyargs, *args.args, *args.kwonlyargs]
        defaults = [None] * (len(args.posonlyargs) + len(args.args) - len(args.defaults)) + list(
            args.defaults
        )
        defaults += list(args.kw_defaults)
        for param, default in zip(params, defaults, strict=False):
            arg = _depends_arg(default) if default is not None else None
            if arg is not None:
                out.append(Dep(mod, param.annotation if isinstance(arg, ast.Constant) else arg))
                continue
            inner = _annotated_dep(param.annotation)
            if inner is not None:
                out.append(Dep(mod, inner))
            elif isinstance(param.annotation, (ast.Name, ast.Attribute)):
                found = self.index.definition(mod, dotted(param.annotation))
                if (
                    found
                    and isinstance(found[1], (ast.Assign, ast.AnnAssign))
                    and _annotated_dep(found[1].value)
                ):
                    out.append(Dep(mod, param.annotation))  # an Annotated alias such as CurrentUser
        return out

    # -- endpoints -----------------------------------------------------------

    def extract(self) -> list[Route]:
        self._collect_routers()
        self._collect_includes()
        routes: list[Route] = []
        for mod in self.index:
            if (
                "fastapi" not in mod.text
                and "starlette" not in mod.text
                and not any(k[0] == mod.name for k in self.routers)
            ):
                continue
            for node in ast.walk(mod.tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    routes.extend(self._endpoint_routes(mod, node))
        return routes

    def _endpoint_routes(self, mod: Module, func: ast.AST) -> list[Route]:
        out: list[Route] = []
        for dec in func.decorator_list:
            if not (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute)):
                continue
            verb = dec.func.attr
            if verb not in HTTP_METHODS and verb != "api_route":
                continue
            key = self.router_key(mod, dec.func.value)
            if key is None:
                continue
            if verb == "api_route":
                methods = literal(kw(dec, "methods"))
                methods = (
                    [m.upper() for m in methods] if isinstance(methods, (list, tuple)) else ["GET"]
                )
            else:
                methods = [verb.upper()]
            path = path_value(dec.args[0] if dec.args else kw(dec, "path"), self.constants)
            endpoint_deps = _deps_from_list(mod, kw(dec, "dependencies")) + self.param_deps(
                mod, func
            )
            for prefix, inherited in self.mounts(key):
                auth_dep = None
                role = False
                for dep in [*inherited, *endpoint_deps]:
                    is_auth, is_role = self.dep_is_auth(dep)
                    if is_auth and auth_dep is None:
                        auth_dep = dep
                    role = role or (is_auth and is_role)
                out.append(
                    Route(
                        methods=methods,
                        path=join_paths(prefix, path) if path not in ("", "/") or prefix else "/",
                        handler=func.name,
                        file=mod.rel,
                        line=dec.lineno,
                        framework="FastAPI",
                        auth="required" if auth_dep else "public",
                        auth_via=f"Depends({auth_dep.name})" if auth_dep else None,
                        role_check=role,
                    )
                )
        return out


def extract_fastapi(index: ModuleIndex) -> list[Route]:
    return FastAPIExtractor(index).extract()
