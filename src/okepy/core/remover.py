"""FeatureRemover engine for okepy remove.

Handles dependency warning checks, conservative file removal, user file protection,
idempotency, and dry-run reporting.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from okepy.core.config import default_config
from okepy.core.context import ProjectContext, build_context
from okepy.core.inspector import ProjectInspector
from okepy.core.registry import get_feature, list_features
from okepy.plugins.loader import load_features


@dataclass
class RemoveStepResult:
    feature_name: str
    label: str
    status: str  # "removed", "not_installed", "not_found", "canceled"
    dependents: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    messages: list[str] = field(default_factory=list)


class FeatureRemover:
    """Engine that executes or dry-runs 'okepy remove <feature>' operations."""

    def __init__(self, target_dir: Path | str | None = None, dry_run: bool = False) -> None:
        self.root = Path(target_dir or Path.cwd()).resolve()
        self.dry_run = dry_run
        load_features()

    def _resolve_context(self) -> ProjectContext:
        inspector = ProjectInspector(self.root)
        profile = inspector.inspect()

        cfg = default_config(name=profile.project_name)
        if profile.framework.lower() in ("django", "fastapi", "flask"):
            cfg.framework = profile.framework.lower()  # type: ignore[assignment]

        ctx = build_context(cfg, base_dir=self.root.parent)
        ctx.project_dir = self.root
        ctx.set("selected_features", profile.detected_features)
        return ctx

    def find_dependents(self, feature_name: str, context: ProjectContext) -> list[str]:
        """Return list of installed features that declare *feature_name* as a dependency."""
        dependents = []
        for feat in list_features():
            if feat.name == feature_name:
                continue
            if feature_name in feat.dependencies:
                if feat.is_installed(context):
                    dependents.append(feat.summary())
        return dependents

    def remove(self, feature_name: str, force_dependents: bool = False) -> RemoveStepResult:
        context = self._resolve_context()
        feat = get_feature(feature_name)

        if feat is None:
            return RemoveStepResult(
                feature_name=feature_name,
                label=feature_name,
                status="not_found",
                messages=[f"Unknown feature '{feature_name}'."],
            )

        if not feat.is_installed(context):
            return RemoveStepResult(
                feature_name=feat.name,
                label=feat.summary(),
                status="not_installed",
                messages=[f"Feature '{feat.name}' is not currently installed or configured."],
            )

        dependents = self.find_dependents(feature_name, context)
        warnings = []
        if dependents:
            warnings.append(
                f"'{feat.summary()}' is currently used by:\n"
                + "\n".join(f"- {dep}" for dep in dependents)
                + f"\nRemoving {feat.summary()} may break dependent feature(s)."
            )

        plans = feat.plan_remove(context)
        if self.dry_run:
            return RemoveStepResult(
                feature_name=feat.name,
                label=feat.summary(),
                status="removed",
                dependents=dependents,
                warnings=warnings,
                messages=[f"[Dry-run] Would remove {feat.summary()}"] + (plans or ["No files to remove."]),
            )

        feat.remove(context)
        curr = context.features
        if feat.name in curr:
            curr.remove(feat.name)
            context.set("selected_features", curr)


        return RemoveStepResult(
            feature_name=feat.name,
            label=feat.summary(),
            status="removed",
            dependents=dependents,
            warnings=warnings,
            messages=[f"✓ {feat.summary()} removed"] + (plans or ["Cleaned up feature files."]),
        )
