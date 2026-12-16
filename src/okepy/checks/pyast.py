"""AST helpers shared by framework-aware checks."""

from __future__ import annotations

import ast
import re
from typing import Any

UNKNOWN = object()  # value that isn't a plain literal (env lookups, calls, names, ...)

ENV_FUNCS = {"getenv", "get", "env", "config", "bool", "str", "int", "list", "Env", "environ"}


EXCEPT_TUPLE = re.compile(r"^(\s*except\*?\s+)(?!\()([^:#]+?,[^:#]+?)(\s+as\s+\w+)?\s*:")
MAX_REPAIRS = 25


def parse(text: str | None) -> ast.Module | None:
    """Parse Python source, tolerating syntax newer than the running interpreter.

    Unparenthesized ``except A, B:`` (PEP 758) is rewritten; any other line that won't parse is
    replaced with ``pass`` so the rest of the file can still be analysed. Line numbers are kept.
    """
    if not text:
        return None
    try:
        return ast.parse(text)
    except (SyntaxError, ValueError):
        pass
    lines = text.splitlines()
    lines = [
        EXCEPT_TUPLE.sub(lambda m: f"{m.group(1)}({m.group(2)}){m.group(3) or ''}:", ln)
        for ln in lines
    ]
    for _ in range(MAX_REPAIRS):
        try:
            return ast.parse("\n".join(lines))
        except SyntaxError as exc:
            lineno = exc.lineno or 0
            if not 1 <= lineno <= len(lines):
                return None
            bad = lines[lineno - 1]
            indent = bad[: len(bad) - len(bad.lstrip())]
            stripped = bad.strip()
            if isinstance(exc, IndentationError) and "unexpected indent" in str(exc.msg):
                prev = next((ln for ln in reversed(lines[: lineno - 1]) if ln.strip()), "")
                indent = prev[: len(prev) - len(prev.lstrip())]
            replacement = indent + (
                "except Exception:" if stripped.startswith("except") else "pass"
            )
            if replacement == bad:
                return None
            lines[lineno - 1] = replacement
        except ValueError:
            return None
    return None


def literal(node: ast.AST | None) -> Any:
    """The Python value of a literal node, or UNKNOWN."""
    if node is None:
        return UNKNOWN
    try:
        return ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        return UNKNOWN


def dotted(node: ast.AST) -> str:
    """'os.environ.get' for an Attribute/Name chain, '' otherwise."""
    parts: list[str] = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return ""


def is_env_lookup(node: ast.AST | None) -> bool:
    """True for os.environ[...], os.getenv(...), env(...), config(...) and similar."""
    if isinstance(node, ast.Subscript):
        return "environ" in dotted(node.value)
    if isinstance(node, ast.Call):
        name = dotted(node.func)
        return (
            "environ" in name
            or "getenv" in name
            or name.split(".")[-1] in ENV_FUNCS
            or name.startswith("env.")
        )
    return False


def env_default(node: ast.AST | None) -> Any:
    """For os.getenv("X", "fallback") / env("X", default="fallback") return the fallback literal."""
    if not isinstance(node, ast.Call) or not is_env_lookup(node):
        return UNKNOWN
    for kw in node.keywords:
        if kw.arg == "default":
            return literal(kw.value)
    if len(node.args) >= 2:
        return literal(node.args[1])
    return UNKNOWN


def assignments(tree: ast.Module) -> dict[str, tuple[ast.AST, int]]:
    """Module-level ``NAME = value`` assignments (last one wins) -> (value node, line)."""
    out: dict[str, tuple[ast.AST, int]] = {}
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign):
            for target in stmt.targets:
                if isinstance(target, ast.Name):
                    out[target.id] = (stmt.value, stmt.lineno)
        elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name) and stmt.value:
            out[stmt.target.id] = (stmt.value, stmt.lineno)
    return out


def calls(tree: ast.AST) -> list[ast.Call]:
    return [n for n in ast.walk(tree) if isinstance(n, ast.Call)]


def kwarg(call: ast.Call, name: str) -> ast.AST | None:
    for kw in call.keywords:
        if kw.arg == name:
            return kw.value
    return None
