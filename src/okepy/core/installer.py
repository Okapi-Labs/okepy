"""FeatureInstaller engine for okepy add.

Handles dependency resolution, compatibility checks, idempotency, dry-run mode,
and feature installation reporting.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from okepy.core.config import default_config
from okepy.core.context import ProjectContext, build_context
from okepy.core.inspector import ProjectInspector
from okepy.core.registry import get_feature, order_features
from okepy.plugins.loader import load_features


@dataclass
class InstallStepResult:
    feature_name: str
    label: str
    status: str  # "installed", "already_configured", "incompatible", "not_found"
    messages: list[str] = field(default_factory=list)


class FeatureInstaller:
    """Engine that executes or dry-runs 'okepy add <feature>' operations."""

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

    def install(self, feature_name: str) -> list[InstallStepResult]:
        context = self._resolve_context()
        feat = get_feature(feature_name)
        if feat is None:
            return [
                InstallStepResult(
                    feature_name=feature_name,
                    label=feature_name,
                    status="not_found",
                    messages=[f"Unknown feature '{feature_name}'."],
                )
            ]

        ordered_names = order_features([feature_name])
        results: list[InstallStepResult] = []

        for name in ordered_names:
            f = get_feature(name)
            if f is None:
                continue

            if not f.is_compatible(context):
                results.append(
                    InstallStepResult(
                        feature_name=f.name,
                        label=f.summary(),
                        status="incompatible",
                        messages=[
                            f"Feature '{f.name}' is incompatible with framework '{context.config.framework}'."
                        ],
                    )
                )
                continue

            if f.is_installed(context):
                results.append(
                    InstallStepResult(
                        feature_name=f.name,
                        label=f.summary(),
                        status="already_configured",
                        messages=[f"✓ {f.summary()} already configured", "Nothing to change."],
                    )
                )
                continue

            # Plan or execute
            plans = f.plan_install(context)
            if self.dry_run:
                results.append(
                    InstallStepResult(
                        feature_name=f.name,
                        label=f.summary(),
                        status="installed",
                        messages=[f"[Dry-run] Would install {f.summary()}"] + plans,
                    )
                )
            else:
                f.install(context)
                curr = context.features
                if f.name not in curr:
                    curr.append(f.name)
                    context.set("selected_features", curr)

                
                messages = [f"✓ {f.summary()} configured"] + (plans or ["Installation complete."])
                results.append(
                    InstallStepResult(
                        feature_name=f.name,
                        label=f.summary(),
                        status="installed",
                        messages=messages,
                    )
                )

        return results
