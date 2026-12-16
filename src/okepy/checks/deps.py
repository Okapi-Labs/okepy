"""Find declared dependencies along with the file and line they were declared on."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import tomlkit

REQ_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(\[[^\]]*\])?\s*(.*)$")


def normalize(name: str) -> str:
    """PEP 503 normalized package name."""
    return re.sub(r"[-_.]+", "-", name).lower()


@dataclass(frozen=True)
class Dependency:
    name: str  # normalized
    raw: str  # as written
    spec: str  # version specifier part ("" if unpinned)
    file: str
    line: int | None

    @property
    def pinned(self) -> bool:
        return "==" in self.spec or "===" in self.spec


def parse_requirement(text: str) -> tuple[str, str] | None:
    """Return (name, spec) for a PEP 508 string, or None for URLs, paths and options."""
    text = text.split("#", 1)[0].split(";", 1)[0].strip()
    if not text or text.startswith(("-", ".", "/")) or "://" in text or " @ " in text:
        return None
    m = REQ_NAME.match(text)
    if not m:
        return None
    return m.group(1), m.group(3).strip()


def _requirements_file(path: Path, rel_path: str) -> list[Dependency]:
    out: list[Dependency] = []
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return out
    for lineno, line in enumerate(lines, start=1):
        parsed = parse_requirement(line)
        if parsed:
            name, spec = parsed
            out.append(Dependency(normalize(name), name, spec, rel_path, lineno))
    return out


def _line_of(text_lines: list[str], needle: str) -> int | None:
    for i, line in enumerate(text_lines, start=1):
        if needle in line:
            return i
    return None


def _pyproject(path: Path, rel_path: str) -> list[Dependency]:
    try:
        text = path.read_text(encoding="utf-8")
        data = tomlkit.parse(text).unwrap()
    except Exception:
        return []
    lines = text.splitlines()
    specs: list[str] = []

    project = data.get("project", {})
    specs += list(project.get("dependencies", []))
    for group in project.get("optional-dependencies", {}).values():
        specs += list(group)
    for group in data.get("dependency-groups", {}).values():
        specs += [s for s in group if isinstance(s, str)]
    specs += list(data.get("tool", {}).get("uv", {}).get("dev-dependencies", []))

    out: list[Dependency] = []
    for s in specs:
        parsed = parse_requirement(str(s))
        if parsed:
            name, spec = parsed
            out.append(Dependency(normalize(name), name, spec, rel_path, _line_of(lines, str(s))))

    poetry = data.get("tool", {}).get("poetry", {})
    tables = [poetry.get("dependencies", {}), poetry.get("dev-dependencies", {})]
    tables += [g.get("dependencies", {}) for g in poetry.get("group", {}).values()]
    for table in tables:
        for name, value in table.items():
            if name.lower() == "python":
                continue
            if isinstance(value, dict) and ("path" in value or "git" in value or "url" in value):
                continue
            spec = (
                value
                if isinstance(value, str)
                else str(value.get("version", ""))
                if isinstance(value, dict)
                else ""
            )
            pinned = spec and spec[0].isdigit()
            out.append(
                Dependency(
                    normalize(name),
                    name,
                    f"=={spec}" if pinned else spec,
                    rel_path,
                    _line_of(lines, name),
                )
            )
    return out


def find_dependencies(root: Path) -> list[Dependency]:
    """All dependencies declared in pyproject.toml and requirements files under root."""
    deps: list[Dependency] = []
    pyproject = root / "pyproject.toml"
    if pyproject.is_file():
        deps += _pyproject(pyproject, "pyproject.toml")
    req_files = sorted(root.glob("requirements*.txt")) + sorted(root.glob("requirements/*.txt"))
    for req in req_files:
        deps += _requirements_file(req, req.relative_to(root).as_posix())
    return deps


def has_lockfile(root: Path) -> bool:
    return any(
        (root / name).is_file()
        for name in (
            "uv.lock",
            "poetry.lock",
            "pdm.lock",
            "Pipfile.lock",
            "requirements.lock",
            "pylock.toml",
        )
    )
