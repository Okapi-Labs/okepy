"""State reconciliation engine for okepy diff and okepy apply.

Compares DESIRED STATE (from okepy.yaml) with ACTUAL STATE (detected via ProjectInspector),
computes diffs, and reconciles state idempotently.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from okepy.core.declarative import parse_okepy_yaml
from okepy.core.inspector import ProjectInspector
from okepy.core.installer import FeatureInstaller
from okepy.core.remover import FeatureRemover


@dataclass
class StateDiff:
    project_name: str
    desired_framework: str
    actual_framework: str
    added_features: list[str] = field(default_factory=list)
    removed_features: list[str] = field(default_factory=list)
    modified_features: list[str] = field(default_factory=list)

    @property
    def is_in_sync(self) -> bool:
        return (
            len(self.added_features) == 0
            and len(self.removed_features) == 0
            and len(self.modified_features) == 0
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_name": self.project_name,
            "desired_framework": self.desired_framework,
            "actual_framework": self.actual_framework,
            "in_sync": self.is_in_sync,
            "added_features": self.added_features,
            "removed_features": self.removed_features,
            "modified_features": self.modified_features,
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)


class StateReconciler:
    """Engine that reconciles desired state (okepy.yaml) with actual state."""

    def __init__(self, target_dir: Path | str | None = None) -> None:
        self.root = Path(target_dir or Path.cwd()).resolve()

    def compute_diff(self) -> StateDiff:
        yaml_file = self.root / "okepy.yaml"
        if not yaml_file.exists():
            yaml_file = self.root / "okepy.yml"
        if not yaml_file.exists():
            raise FileNotFoundError(
                f"No okepy.yaml file found in {self.root}. Create one or run okepy init."
            )

        desired_cfg = parse_okepy_yaml(yaml_file)
        desired_features = set(desired_cfg.extract_desired_features())

        inspector = ProjectInspector(self.root)
        actual_profile = inspector.inspect()
        from okepy.core.registry import get_feature
        actual_features = {f for f in actual_profile.detected_features if get_feature(f) is not None}

        added = sorted(desired_features - actual_features)
        removed = sorted(actual_features - desired_features)

        modified = []

        if desired_cfg.project.framework.lower() != actual_profile.framework.lower() and actual_profile.framework != "None":
            modified.append(
                f"framework (desired: {desired_cfg.project.framework}, actual: {actual_profile.framework})"
            )

        return StateDiff(
            project_name=desired_cfg.project.name,
            desired_framework=desired_cfg.project.framework,
            actual_framework=actual_profile.framework,
            added_features=added,
            removed_features=removed,
            modified_features=modified,
        )

    def apply(self, dry_run: bool = False) -> list[str]:
        diff = self.compute_diff()
        actions = []

        installer = FeatureInstaller(self.root, dry_run=dry_run)
        for feat in diff.added_features:
            res = installer.install(feat)
            for r in res:
                actions.extend(r.messages)

        remover = FeatureRemover(self.root, dry_run=dry_run)
        for feat in diff.removed_features:
            res = remover.remove(feat, force_dependents=True)
            actions.extend(res.messages)

        return actions
