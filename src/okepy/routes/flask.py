"""Flask route extraction (app routes, blueprints, Flask-RESTful resources)."""

from __future__ import annotations

import ast
from dataclasses import dataclass, field

from okepy.checks.pyast import dotted, literal
from okepy.routes.auth import AUTH_NAME, is_auth_name, is_role_name
from okepy.routes.common import (
    call_name,
    class_string_constants,
    decorator_names,
    join_paths,
    kw,
    path_value,
)
from okepy.routes.models import Route
from okepy.routes.modules import Module, ModuleIndex

VERBS = {"get", "post", "put", "patch", "delete"}
ROUTE_DECORATORS = VERBS | {"route"}
GUARD_HINT = (
    "abort(401",
    "abort(403",
    "verify_jwt_in_request",
    "is_authenticated",
    "Unauthorized",
    "Forbidden",
)

Key = tuple[str, str]


@dataclass
class Holder:
    """A Flask app, a Blueprint or a Flask-RESTful Api."""

    key: Key
    kind: str  # "app" | "blueprint" | "api"
    prefix: ast.AST | None = None
    target: ast.AST | None = None  # for Api(app_or_bp)
    mod: Module | None = None
    parents: list[tuple[Key, ast.AST | None]] = field(default_factory=list)
    guard: str | None = None  # name of a before_request function that checks auth


class FlaskExtractor:
    def __init__(self, index: ModuleIndex) -> None:
        self.index = index
        self.holders: dict[Key, Holder] = {}
        self.constants = class_string_constants(index)

    def key_for(self, mod: Module, expr: ast.AST) -> Key | None:
        name = dotted(expr)
        if not name:
            return None
        if (mod.name, name) in self.holders:
            return (mod.name, name)
        found = self.index.resolve(mod, name)
        if found and found[1] and (found[0].name, found[1]) in self.holders:
            return (found[0].name, found[1])
        return None

    def _collect_holders(self) -> None:
        for mod in self.index:
            if "flask" not in mod.text.lower():
                continue
            for node in ast.walk(mod.tree):
                if (
                    isinstance(node, ast.Assign)
                    and len(node.targets) == 1
                    and isinstance(node.targets[0], ast.Name)
                ):
                    kind = call_name(node.value).split(".")[-1]
                    key = (mod.name, node.targets[0].id)
                    if kind == "Flask":
                        self.holders[key] = Holder(key, "app", mod=mod)
                    elif kind == "Blueprint":
                        self.holders[key] = Holder(
                            key, "blueprint", prefix=kw(node.value, "url_prefix"), mod=mod
                        )
                    elif kind == "Api" and (
                        "flask_restful" in mod.text or "flask_restx" in mod.text
                    ):
                        target = node.value.args[0] if node.value.args else kw(node.value, "app")
                        self.holders[key] = Holder(
                            key, "api", prefix=kw(node.value, "prefix"), target=target, mod=mod
                        )

    def _collect_links(self) -> None:
        for holder in list(self.holders.values()):
            if holder.kind == "api" and holder.target is not None:
                parent = self.key_for(holder.mod, holder.target)
                if parent:
                    holder.parents.append((parent, None))
        for mod in self.index:
            for node in ast.walk(mod.tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    if node.func.attr == "register_blueprint" and node.args:
                        parent, child = (
                            self.key_for(mod, node.func.value),
                            self.key_for(mod, node.args[0]),
                        )
                        if parent and child:
                            self.holders[child].parents.append((parent, kw(node, "url_prefix")))
                    elif node.func.attr == "init_app" and node.args:  # api.init_app(app)
                        child, parent = (
                            self.key_for(mod, node.func.value),
                            self.key_for(mod, node.args[0]),
                        )
                        if parent and child and self.holders[child].kind == "api":
                            self.holders[child].parents.append((parent, None))
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    for dec in node.decorator_list:
                        target = dec.func if isinstance(dec, ast.Call) else dec
                        if isinstance(target, ast.Attribute) and target.attr == "before_request":
                            key = self.key_for(mod, target.value)
                            body = ast.get_source_segment(mod.text, node) or ""
                            if key and (
                                AUTH_NAME.search(node.name) or any(h in body for h in GUARD_HINT)
                            ):
                                self.holders[key].guard = node.name

    def mounts(self, key: Key, seen: frozenset[Key] = frozenset()) -> list[tuple[str, str | None]]:
        """(path prefix, before_request guard) for every place this app/blueprint is mounted."""
        holder = self.holders[key]
        own = path_value(holder.prefix, self.constants)
        if not holder.parents or key in seen:
            return [(own, holder.guard)]
        out = []
        for parent, reg_prefix in holder.parents:
            # In Flask, url_prefix passed to register_blueprint replaces the blueprint's own.
            mine = path_value(reg_prefix, self.constants) if reg_prefix is not None else own
            for pprefix, pguard in self.mounts(parent, seen | {key}):
                out.append((join_paths(pprefix, mine), holder.guard or pguard))
        return out

    def _auth(self, decorators: list[str], guard: str | None) -> tuple[str, str | None, bool]:
        for name in decorators:
            last = name.split(".")[-1]
            if last in ROUTE_DECORATORS or last in ("exempt", "cache", "cached", "limit"):
                continue
            if is_auth_name(name):
                return "required", f"@{name}", is_role_name(name)
        if guard:
            return "required", f"before_request {guard}", is_role_name(guard)
        return "public", None, False

    def extract(self) -> list[Route]:
        self._collect_holders()
        if not self.holders:
            return []
        self._collect_links()
        routes: list[Route] = []
        for mod in self.index:
            if "flask" not in mod.text.lower() and not any(k[0] == mod.name for k in self.holders):
                continue
            for node in ast.walk(mod.tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    routes.extend(self._function_routes(mod, node))
                elif (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "add_resource"
                ):
                    routes.extend(self._resource_routes(mod, node))
        return routes

    def _function_routes(self, mod: Module, func: ast.AST) -> list[Route]:
        out: list[Route] = []
        decorators = decorator_names(func)
        csrf_exempt = any(d.split(".")[-1] in ("exempt", "csrf_exempt") for d in decorators)
        for dec in func.decorator_list:
            if not (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute)):
                continue
            verb = dec.func.attr
            if verb not in ROUTE_DECORATORS:
                continue
            key = self.key_for(mod, dec.func.value)
            if key is None or self.holders[key].kind == "api":
                continue
            if verb == "route":
                methods = literal(kw(dec, "methods"))
                methods = (
                    sorted(m.upper() for m in methods)
                    if isinstance(methods, (list, tuple, set))
                    else ["GET"]
                )
            else:
                methods = [verb.upper()]
            path = path_value(dec.args[0] if dec.args else kw(dec, "rule"), self.constants)
            for prefix, guard in self.mounts(key):
                auth, via, role = self._auth(decorators, guard)
                out.append(
                    Route(
                        methods=methods,
                        path=join_paths(prefix, path),
                        handler=func.name,
                        file=mod.rel,
                        line=dec.lineno,
                        framework="Flask",
                        auth=auth,
                        auth_via=via,
                        role_check=role,
                        csrf_exempt=csrf_exempt,
                    )
                )
        return out

    def _resource_routes(self, mod: Module, call: ast.Call) -> list[Route]:
        key = self.key_for(mod, call.func.value)
        if key is None or not call.args:
            return []
        found = self.index.definition(mod, dotted(call.args[0]))
        if not found or not isinstance(found[1], ast.ClassDef):
            return []
        owner, cls = found
        class_decorators: list[str] = []
        for stmt in cls.body:
            is_decorators = isinstance(stmt, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id in ("decorators", "method_decorators")
                for t in stmt.targets
            )
            if is_decorators and isinstance(stmt.value, (ast.List, ast.Tuple)):
                class_decorators += [
                    dotted(e.func if isinstance(e, ast.Call) else e) for e in stmt.value.elts
                ]
        out: list[Route] = []
        for path_node in call.args[1:]:
            path = path_value(path_node, self.constants)
            for prefix, guard in self.mounts(key):
                for stmt in cls.body:
                    if (
                        isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef))
                        and stmt.name in VERBS
                    ):
                        auth, via, role = self._auth(
                            class_decorators + decorator_names(stmt), guard
                        )
                        out.append(
                            Route(
                                methods=[stmt.name.upper()],
                                path=join_paths(prefix, path),
                                handler=f"{cls.name}.{stmt.name}",
                                file=owner.rel,
                                line=stmt.lineno,
                                framework="Flask",
                                auth=auth,
                                auth_via=via,
                                role_check=role,
                            )
                        )
        return out


def extract_flask(index: ModuleIndex) -> list[Route]:
    return FlaskExtractor(index).extract()
