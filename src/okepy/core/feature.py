"""The Feature contract — the heart of okepy's modular, plugin-driven design.

A :class:`Feature` is a self-contained, independently-installable capability
(auth, jwt, docker, …). It is responsible for its own package installs, file
edits, template generation, config updates, URL registration, and app creation.
Features must not edit unrelated features' files.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from okepy.core.context import ProjectContext


class Feature(ABC):
    """Base class for every installable capability.

    Subclass this to add a feature. Built-in features live under
    ``okepy.features.*``; third-party plugins subclass it too and register via
    the ``okepy.features`` entry-point group.
    """

    #: Unique, stable identifier. Should be a valid Python identifier and match
    #: the corresponding :class:`okepy.core.config.FeatureName` where applicable.
    name: str = ""

    #: Human-friendly label shown in prompts.
    label: str = ""

    #: Short human-friendly description of what this feature does.
    description: str = ""

    #: Names of features that must be installed before this one.
    dependencies: set[str] = frozenset()  # type: ignore[assignment]

    #: Feature names that are mutually exclusive with this one (optional).
    conflicts: set[str] = frozenset()  # type: ignore[assignment]

    #: List of framework names this feature supports (e.g. ["django", "fastapi"]).
    #: Empty list means compatible with all frameworks.
    compatible_frameworks: list[str] = []

    #: Relative file paths created by this feature.
    files_created: list[str] = []

    #: Relative file paths modified by this feature.
    files_modified: list[str] = []

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        if not cls.name:
            raise TypeError(f"Feature subclass {cls.__name__} must define a non-empty `name`.")

    def is_compatible(self, context: ProjectContext) -> bool:
        """Return True if this feature can be applied to the given context."""
        if self.compatible_frameworks:
            fw = context.config.framework.value if hasattr(context.config.framework, "value") else str(context.config.framework)
            if fw.lower() not in [f.lower() for f in self.compatible_frameworks]:
                return False
        return True

    def is_installed(self, context: ProjectContext) -> bool:
        """Return True if the feature is already installed/configured in the project context."""
        if context.feature_enabled(self.name):
            return True
        # Check files created on disk
        if self.files_created:
            return all((context.project_dir / Path(f)).exists() for f in self.files_created)
        return False

    @abstractmethod
    def install(self, context: ProjectContext) -> None:
        """Apply the feature to the project described by ``context``.

        Implementations should be idempotent where reasonable and should only
        touch files/state related to this feature.
        """
        raise NotImplementedError

    def remove(self, context: ProjectContext) -> None:
        """Remove the feature from the project described by ``context``.

        Implementations should cleanly delete generated files and revert modifications
        where safe to do so.
        """
        for rel_path in self.files_created:
            target = context.project_dir / rel_path
            if target.exists() and target.is_file():
                target.unlink()

    def plan_install(self, context: ProjectContext) -> list[str]:
        """Return a human-readable list of changes that install() would perform."""
        plan = []
        deps = self.base_dependencies(context)
        if deps:
            plan.append(f"Install dependency package(s): {', '.join(deps)}")
        for f in self.files_created:
            plan.append(f"Create file: {f}")
        for f in self.files_modified:
            plan.append(f"Modify file: {f}")
        envs = self.required_env()
        if envs:
            plan.append(f"Add environment variable(s): {', '.join(envs)}")
        return plan

    def plan_remove(self, context: ProjectContext) -> list[str]:
        """Return a human-readable list of changes that remove() would perform."""
        plan = []
        for f in self.files_created:
            target = context.project_dir / f
            if target.exists():
                plan.append(f"Remove generated file: {f}")
        for f in self.files_modified:
            plan.append(f"Clean up modifications in: {f}")
        return plan

    def base_dependencies(self, context: ProjectContext | None = None) -> list[str]:
        """PyPI packages this feature requires."""
        return []

    def required_env(self) -> list[str]:
        """Return environment-variable names this feature expects in ``.env.example``."""
        return []

    def summary(self) -> str:
        return self.description or self.label or self.name

