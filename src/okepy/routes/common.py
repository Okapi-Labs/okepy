"""Helpers shared by the framework extractors."""

from __future__ import annotations

import ast
import re

from okepy.checks.pyast import dotted, literal
from okepy.routes.modules import ModuleIndex


def join_paths(*parts: str) -> str:
    path = "/".join(p.strip("/") for p in parts if p and p.strip("/"))
    last = next((p for p in reversed(parts) if p), "")
    trailing = last.endswith("/") and path != ""
    return "/" + path + ("/" if trailing else "")


def class_string_constants(index: ModuleIndex) -> dict[str, str]:
    """String defaults of class attributes (e.g. Settings.API_V1_STR = "/api/v1"), when unique by name."""
    seen: dict[str, set[str]] = {}
    for mod in index:
        for node in ast.walk(mod.tree):
            if not isinstance(node, ast.ClassDef):
                continue
            for stmt in node.body:
                target = value = None
                if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                    target, value = stmt.target.id, stmt.value
                elif (
                    isinstance(stmt, ast.Assign)
                    and len(stmt.targets) == 1
                    and isinstance(stmt.targets[0], ast.Name)
                ):
                    target, value = stmt.targets[0].id, stmt.value
                v = literal(value)
                if target and isinstance(v, str) and v.startswith("/"):
                    seen.setdefault(target, set()).add(v)
    return {k: next(iter(v)) for k, v in seen.items() if len(v) == 1}


def path_value(node: ast.AST | None, constants: dict[str, str]) -> str:
    """A route path or prefix as text. Non-literal parts become {NAME}."""
    if node is None:
        return ""
    value = literal(node)
    if isinstance(value, str):
        return value
    if isinstance(node, ast.JoinedStr):
        out = ""
        for part in node.values:
            if isinstance(part, ast.Constant):
                out += str(part.value)
            elif isinstance(part, ast.FormattedValue):
                out += path_value(part.value, constants)
        return out
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return path_value(node.left, constants) + path_value(node.right, constants)
    name = dotted(node).split(".")[-1]
    if name in constants:
        return constants[name]
    return "{" + (name or "?") + "}"


def kw(call: ast.Call, name: str) -> ast.AST | None:
    for k in call.keywords:
        if k.arg == name:
            return k.value
    return None


def call_name(node: ast.AST) -> str:
    return dotted(node.func) if isinstance(node, ast.Call) else ""


def decorator_names(func: ast.AST) -> list[str]:
    names = []
    for d in getattr(func, "decorator_list", []):
        target = d.func if isinstance(d, ast.Call) else d
        names.append(dotted(target))
    return names


SLASHES = re.compile(r"/{2,}")
