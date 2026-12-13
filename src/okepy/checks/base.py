"""The Check interface, the context checks run in, and the check registry."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path

from okepy.checks import git
from okepy.checks.files import iter_files, read_text, rel
from okepy.checks.models import Finding


@dataclass
class CheckContext:
    """Everything a check needs to know about the project being scanned."""

    root: Path
    framework: str = "None"
    dependencies: list[str] = field(default_factory=list)
    offline: bool = False
    changed_files: set[str] | None = None  # None means "scan everything"
    since: str | None = None  # git ref of `okepy check --since`
    _files: list[Path] | None = field(default=None, repr=False)
    _text_cache: dict[Path, str | None] = field(default_factory=dict, repr=False)
    _tracked: frozenset[str] | None = field(default=None, repr=False)
    _tracked_loaded: bool = field(default=False, repr=False)

    def tracked(self) -> frozenset[str] | None:
        """Files tracked by git (relative paths), or None when the project isn't a git repo."""
        if not self._tracked_loaded:
            self._tracked = git.tracked_files(self.root)
            self._tracked_loaded = True
        return self._tracked

    def files(self) -> list[Path]:
        """All project files (absolute paths), cached."""
        if self._files is None:
            self._files = sorted(iter_files(self.root))
        return self._files

    def text(self, path: Path) -> str | None:
        if path not in self._text_cache:
            self._text_cache[path] = read_text(path)
        return self._text_cache[path]

    def rel(self, path: Path) -> str:
        return rel(path, self.root)

    def python_files(self) -> list[Path]:
        return [p for p in self.files() if p.suffix == ".py"]


class Check(ABC):
    """A group of related rules. Subclasses set ``name`` and implement ``run``."""

    name: str = ""
    description: str = ""

    @abstractmethod
    def run(self, ctx: CheckContext) -> list[Finding]:
        """Return the findings for this project."""


_REGISTRY: dict[str, type[Check]] = {}


def register(cls: type[Check]) -> type[Check]:
    """Class decorator that adds a check to the registry."""
    if not cls.name:
        raise ValueError(f"{cls.__name__} must define a name")
    _REGISTRY[cls.name] = cls
    return cls


def all_checks() -> list[Check]:
    """Instances of every registered check, in registration order."""
    import okepy.checks.packs  # noqa: F401  (registers built-in packs)

    return [cls() for cls in _REGISTRY.values()]
