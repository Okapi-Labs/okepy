"""An index of the project's Python modules and what each one imports."""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path

from okepy.checks.files import iter_files, read_text, rel

TEST_PATH = re.compile(r"(?i)(^|/)(tests?|testing)/|(^|/)(test_[^/]*|[^/]*_test|conftest)\.py$")
MIGRATIONS = re.compile(r"(^|/)migrations/")


@dataclass
class Module:
    name: str  # dotted, e.g. "app.api.routes.items"
    rel: str  # file path relative to the project root
    tree: ast.Module
    text: str
    is_package: bool = False
    defs: dict[str, ast.AST] = field(
        default_factory=dict
    )  # top-level functions, classes, assignments
    imports: dict[str, tuple[str, str | None]] = field(
        default_factory=dict
    )  # local -> (module, attr)


def _module_name(rel_path: str) -> tuple[str, bool]:
    parts = rel_path[:-3].split("/")
    is_pkg = parts[-1] == "__init__"
    if is_pkg:
        parts = parts[:-1]
    return ".".join(parts), is_pkg


def _resolve_relative(mod: Module, node: ast.ImportFrom) -> str:
    if not node.level:
        return node.module or ""
    parts = mod.name.split(".")
    base = parts if mod.is_package else parts[:-1]
    base = base[: len(base) - (node.level - 1)] if node.level > 1 else base
    return ".".join([*base, node.module] if node.module else base)


def _index(mod: Module) -> None:
    for stmt in mod.tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            mod.defs[stmt.name] = stmt
        elif isinstance(stmt, ast.Assign):
            for t in stmt.targets:
                if isinstance(t, ast.Name):
                    mod.defs[t.id] = stmt
        elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            mod.defs[stmt.target.id] = stmt
    for node in ast.walk(mod.tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                local = a.asname or a.name.split(".")[0]
                mod.imports[local] = (a.name if a.asname else a.name.split(".")[0], None)
        elif isinstance(node, ast.ImportFrom):
            base = _resolve_relative(mod, node)
            for a in node.names:
                if a.name != "*":
                    mod.imports[a.asname or a.name] = (base, a.name)


class ModuleIndex:
    """All non-test Python modules of a project."""

    def __init__(self, root: Path, files: list[Path] | None = None) -> None:
        self.root = root
        self.modules: dict[str, Module] = {}
        for path in files if files is not None else iter_files(root):
            if path.suffix != ".py":
                continue
            rel_path = rel(path, root)
            if TEST_PATH.search(rel_path) or MIGRATIONS.search(rel_path):
                continue
            text = read_text(path)
            if not text:
                continue
            try:
                tree = ast.parse(text)
            except (SyntaxError, ValueError):
                continue
            name, is_pkg = _module_name(rel_path)
            mod = Module(name=name, rel=rel_path, tree=tree, text=text, is_package=is_pkg)
            _index(mod)
            self.modules[name] = mod

    def __iter__(self):
        return iter(self.modules.values())

    def find(self, dotted: str) -> Module | None:
        """Module by dotted name. Also matches by suffix, since imports may be relative to src/ or app/."""
        if not dotted:
            return None
        if dotted in self.modules:
            return self.modules[dotted]
        matches = [m for n, m in self.modules.items() if n.endswith("." + dotted)]
        return min(matches, key=lambda m: len(m.name)) if matches else None

    def resolve(self, mod: Module, dotted: str, depth: int = 0) -> tuple[Module, str | None] | None:
        """Where a name used in ``mod`` is defined: (module, attribute) or (module, None) for a module."""
        if depth > 5 or not dotted:
            return None
        head, _, rest = dotted.partition(".")
        if head in mod.defs and not rest:
            return mod, head
        if head in mod.imports:
            target, attr = mod.imports[head]
            if attr is None:  # `import x.y as z`
                found = self.find(target)
                return self._descend(found, rest, depth) if found else None
            sub = self.find(f"{target}.{attr}")
            if sub is not None:  # `from pkg import module`
                return self._descend(sub, rest, depth)
            owner = self.find(target)
            if owner is None:
                return None
            if rest:
                return self.resolve(owner, f"{attr}.{rest}", depth + 1)
            if attr in owner.defs:
                return owner, attr
            return self.resolve(owner, attr, depth + 1)  # re-exported name
        return None

    def _descend(self, module: Module, rest: str, depth: int) -> tuple[Module, str | None] | None:
        if not rest:
            return module, None
        head, _, tail = rest.partition(".")
        sub = self.find(f"{module.name}.{head}")
        if sub is not None:
            return self._descend(sub, tail, depth)
        if not tail:
            return (module, head) if head in module.defs else self.resolve(module, head, depth + 1)
        return self.resolve(module, rest, depth + 1)

    def definition(self, mod: Module, dotted: str) -> tuple[Module, ast.AST] | None:
        """The AST node that defines ``dotted`` as seen from ``mod``."""
        found = self.resolve(mod, dotted)
        if not found or found[1] is None:
            return None
        owner, attr = found
        node = owner.defs.get(attr)
        return (owner, node) if node is not None else None
