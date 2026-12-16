"""Declarative project configuration system (okepy.yaml).

Parses okepy.yaml, validates schema and combinations, and computes desired state
features and framework settings.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class ProjectSection(BaseModel):
    name: str = "my-api"
    framework: str = "django"
    type: str = "api"


class DatabaseSection(BaseModel):
    engine: str = "sqlite"  # postgres | mysql | sqlite | none


class AuthSection(BaseModel):
    provider: str = "none"  # jwt | auth | oauth | none


class InfrastructureSection(BaseModel):
    redis: bool = False
    celery: bool = False
    docker: bool = False
    docker_compose: bool = False


class StorageSection(BaseModel):
    provider: str = "none"  # s3 | cloudinary | none


class QualitySection(BaseModel):
    tests: bool = False
    ci: bool = False


class OkepyYamlConfig(BaseModel):
    """Schema for okepy.yaml declarative project configuration."""

    project: ProjectSection = Field(default_factory=ProjectSection)
    database: DatabaseSection = Field(default_factory=DatabaseSection)
    auth: AuthSection = Field(default_factory=AuthSection)
    infrastructure: InfrastructureSection = Field(default_factory=InfrastructureSection)
    storage: StorageSection = Field(default_factory=StorageSection)
    quality: QualitySection = Field(default_factory=QualitySection)

    def extract_desired_features(self) -> list[str]:
        """Convert declarative configuration into a list of feature names."""
        feats = []

        # Database
        db = self.database.engine.lower()
        if db in ("postgres", "postgresql"):
            feats.append("postgres")
        elif db in ("mysql",):
            feats.append("mysql")
        elif db in ("sqlite",):
            feats.append("sqlite")

        # Auth
        auth_prov = self.auth.provider.lower()
        if auth_prov in ("jwt", "auth"):
            feats.append("auth")
            feats.append("jwt")
        elif auth_prov in ("social", "oauth"):
            feats.append("auth")
            feats.append("social")

        # Infrastructure
        if self.infrastructure.redis:
            feats.append("redis")
        if self.infrastructure.celery:
            feats.append("celery")
        if self.infrastructure.docker:
            feats.append("docker")
        if self.infrastructure.docker_compose:
            feats.append("docker_compose")

        # Storage
        st = self.storage.provider.lower()
        if st in ("s3",):
            feats.append("s3")
        elif st in ("cloudinary",):
            feats.append("cloudinary")

        # Quality
        if self.quality.tests:
            feats.append("pytest")
        if self.quality.ci:
            feats.append("github_actions")

        return sorted(set(feats))


def parse_yaml_dict(text: str) -> dict[str, Any]:
    """Lightweight zero-dependency YAML parser for key-value structures in okepy.yaml."""
    data: dict[str, Any] = {}
    current_section: str | None = None

    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        if not line or line.strip().startswith("#"):
            continue

        indent = len(line) - len(line.lstrip())
        stripped = line.strip()

        if ":" not in stripped:
            continue

        key, val = stripped.split(":", 1)
        key = key.strip()
        val = val.strip()

        if indent == 0:
            if not val:
                current_section = key
                data[current_section] = {}
            else:
                data[key] = _parse_val(val)
                current_section = None
        elif indent >= 2 and current_section:
            if val:
                data[current_section][key] = _parse_val(val)

    return data


def _parse_val(val: str) -> Any:
    val_lower = val.lower()
    if val_lower == "true":
        return True
    if val_lower == "false":
        return False
    if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
        return val[1:-1]
    return val


def parse_okepy_yaml(path: Path) -> OkepyYamlConfig:
    """Read and parse okepy.yaml from disk."""
    if not path.exists():
        raise FileNotFoundError(f"Configuration file {path} not found.")

    raw_dict = parse_yaml_dict(path.read_text(encoding="utf-8"))
    return OkepyYamlConfig.model_validate(raw_dict)


def generate_okepy_yaml(config: OkepyYamlConfig) -> str:
    """Serialize OkepyYamlConfig to okepy.yaml string format."""
    return f"""project:
  name: {config.project.name}
  framework: {config.project.framework}
  type: {config.project.type}

database:
  engine: {config.database.engine}

auth:
  provider: {config.auth.provider}

infrastructure:
  redis: {str(config.infrastructure.redis).lower()}
  celery: {str(config.infrastructure.celery).lower()}
  docker: {str(config.infrastructure.docker).lower()}
  docker_compose: {str(config.infrastructure.docker_compose).lower()}

storage:
  provider: {config.storage.provider}

quality:
  tests: {str(config.quality.tests).lower()}
  ci: {str(config.quality.ci).lower()}
"""
