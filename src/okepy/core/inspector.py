"""Project inspection engine for okepy.

Scans an existing codebase to detect framework, Python version, package manager,
database, authentication, background jobs, docker, testing, CI/CD, and overall
project maturity with recommendations.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class ProjectProfile(BaseModel):
    """Structured description of an inspected Python backend project."""

    project_name: str
    project_dir: str
    python_version: str = "Unknown"
    package_manager: str = "pip"
    framework: str = "None"
    project_structure: str = "Flat"
    database: str = "None"
    authentication: str = "None"
    redis: bool = False
    celery: bool = False
    docker: bool = False
    ci_cd: str = "None"
    testing_framework: str = "None"
    env_config: bool = False
    has_lockfile: bool = False
    has_env_example: bool = False
    has_health_check: bool = False
    has_production_settings: bool = False
    has_linters: bool = False
    detected_features: list[str] = Field(default_factory=list)
    maturity_score: int = 0
    recommendations: list[str] = Field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump()

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)


class ProjectInspector:
    """Reusable inspection engine that scans a directory to create a ProjectProfile."""

    def __init__(self, target_dir: Path | str | None = None) -> None:
        self.root = Path(target_dir or Path.cwd()).resolve()

    def inspect(self) -> ProjectProfile:
        name = self.root.name
        dep_content = self._read_all_dependency_files()

        python_ver = self._detect_python_version()
        pkg_manager, has_lock = self._detect_package_manager()
        framework = self._detect_framework(dep_content)
        structure = self._detect_structure()
        database = self._detect_database(dep_content)
        auth = self._detect_auth(dep_content)
        redis = self._detect_redis(dep_content)
        celery = self._detect_celery(dep_content)
        docker = self._detect_docker()
        ci_cd = self._detect_ci_cd()
        testing = self._detect_testing(dep_content)

        env_config = (self.root / ".env").exists() or (self.root / ".env.example").exists()
        has_env_example = (self.root / ".env.example").exists()
        has_health = self._check_health_checks()
        has_prod = self._check_production_settings()
        has_linters = self._check_linters()

        detected_features = []
        if framework != "None":
            detected_features.append(framework.lower())
        if database != "None":
            detected_features.append(database.lower().replace("postgresql", "postgres"))
        if auth != "None":
            detected_features.append("auth")
            if "jwt" in auth.lower():
                detected_features.append("jwt")
        if redis:
            detected_features.append("redis")
        if celery:
            detected_features.append("celery")
        if docker:
            detected_features.append("docker")
        if testing != "None":
            detected_features.append("pytest" if "pytest" in testing.lower() else "testing")
        if ci_cd != "None":
            detected_features.append("github_actions" if "github" in ci_cd.lower() else "ci")

        profile = ProjectProfile(
            project_name=name,
            project_dir=str(self.root),
            python_version=python_ver,
            package_manager=pkg_manager,
            framework=framework,
            project_structure=structure,
            database=database,
            authentication=auth,
            redis=redis,
            celery=celery,
            docker=docker,
            ci_cd=ci_cd,
            testing_framework=testing,
            env_config=env_config,
            has_lockfile=has_lock,
            has_env_example=has_env_example,
            has_health_check=has_health,
            has_production_settings=has_prod,
            has_linters=has_linters,
            detected_features=detected_features,
        )

        profile.maturity_score, profile.recommendations = self._calculate_maturity(profile)
        return profile

    def _read_all_dependency_files(self) -> str:
        content = []
        for filename in [
            "pyproject.toml",
            "requirements.txt",
            "Pipfile",
            "setup.py",
            "setup.cfg",
        ]:
            file_path = self.root / filename
            if file_path.is_file():
                try:
                    content.append(file_path.read_text(encoding="utf-8"))
                except Exception:
                    pass
        # also search subdirectories for requirements files
        for req in self.root.glob("requirements*.txt"):
            try:
                content.append(req.read_text(encoding="utf-8"))
            except Exception:
                pass
        for req in self.root.glob("requirements/*.txt"):
            try:
                content.append(req.read_text(encoding="utf-8"))
            except Exception:
                pass
        return "\n".join(content)

    def _detect_python_version(self) -> str:
        version_file = self.root / ".python-version"
        if version_file.is_file():
            ver = version_file.read_text(encoding="utf-8").strip()
            if ver:
                return ver

        pyproject = self.root / "pyproject.toml"
        if pyproject.is_file():
            txt = pyproject.read_text(encoding="utf-8")
            m = re.search(r'requires-python\s*=\s*["\']([^"\']+)["\']', txt)
            if m:
                return m.group(1).replace(">=", "").replace("==", "").strip()
            m = re.search(r'python\s*=\s*["\']([^"\']+)["\']', txt)
            if m:
                return m.group(1).replace("^", "").replace(">=", "").strip()

        runtime = self.root / "runtime.txt"
        if runtime.is_file():
            txt = runtime.read_text(encoding="utf-8").strip()
            if txt.startswith("python-"):
                return txt.replace("python-", "")

        return "3.12"

    def _detect_package_manager(self) -> tuple[str, bool]:
        if (self.root / "uv.lock").is_file():
            return "uv", True
        if (self.root / "poetry.lock").is_file():
            return "poetry", True
        if (self.root / "Pipfile.lock").is_file():
            return "pipenv", True
        if (self.root / "pdm.lock").is_file():
            return "pdm", True

        pyproject = self.root / "pyproject.toml"
        if pyproject.is_file():
            txt = pyproject.read_text(encoding="utf-8").lower()
            if "[tool.uv]" in txt:
                return "uv", False
            if "[tool.poetry]" in txt:
                return "poetry", False
            if "[tool.pdm]" in txt:
                return "pdm", False

        if (self.root / "requirements.txt").is_file():
            return "pip", False

        return "pip", False

    def _detect_framework(self, dep_content: str) -> str:
        dep_lower = dep_content.lower()
        if "django" in dep_lower:
            return "Django"
        if "fastapi" in dep_lower:
            return "FastAPI"
        if "flask" in dep_lower:
            return "Flask"

        # Check directory structure or files
        if (self.root / "manage.py").is_file():
            return "Django"
        if any(self.root.glob("**/main.py")) or any(self.root.glob("**/app/main.py")):
            return "FastAPI"
        return "None"

    def _detect_structure(self) -> str:
        if (self.root / "src").is_dir():
            return "src-layout"
        if (self.root / "config").is_dir() and (self.root / "apps").is_dir():
            return "modular-django"
        if (self.root / "app").is_dir():
            return "app-dir"
        return "flat"

    def _detect_database(self, dep_content: str) -> str:
        dep_lower = dep_content.lower()
        if "psycopg" in dep_lower or "asyncpg" in dep_lower or "postgresql" in dep_lower:
            return "PostgreSQL"
        if "mysqlclient" in dep_lower or "pymysql" in dep_lower or "aiomysql" in dep_lower:
            return "MySQL"
        if "sqlite3" in dep_lower or "aiosqlite" in dep_lower:
            return "SQLite"

        # Search code for database settings
        settings_files = list(self.root.glob("**/settings/*.py")) + list(
            self.root.glob("**/settings.py")
        )
        for s in settings_files:
            try:
                txt = s.read_text(encoding="utf-8").lower()
                if "postgresql" in txt or "psycopg" in txt:
                    return "PostgreSQL"
                if "mysql" in txt:
                    return "MySQL"
                if "sqlite" in txt:
                    return "SQLite"
            except Exception:
                pass

        if "django" in dep_lower:
            return "SQLite"
        return "None"

    def _detect_auth(self, dep_content: str) -> str:
        dep_lower = dep_content.lower()
        if "djangorestframework-simplejwt" in dep_lower or "pyjwt" in dep_lower or "python-jose" in dep_lower:
            return "JWT"
        if "django-allauth" in dep_lower or "oauth" in dep_lower:
            return "OAuth2"
        if (self.root / "apps" / "users").exists() or (self.root / "apps" / "auth").exists() or (self.root / "users").exists():
            return "Session / Custom"
        return "None"


    def _detect_redis(self, dep_content: str) -> bool:
        if "redis" in dep_content.lower():
            return True
        compose = self.root / "docker-compose.yml"
        if not compose.is_file():
            compose = self.root / "docker-compose.yaml"
        if compose.is_file():
            try:
                return "redis" in compose.read_text(encoding="utf-8").lower()
            except Exception:
                pass
        return False

    def _detect_celery(self, dep_content: str) -> bool:
        return "celery" in dep_content.lower()

    def _detect_docker(self) -> bool:
        return (
            (self.root / "Dockerfile").is_file()
            or (self.root / "docker-compose.yml").is_file()
            or (self.root / "docker-compose.yaml").is_file()
            or (self.root / "compose.yaml").is_file()
        )

    def _detect_ci_cd(self) -> str:
        if (self.root / ".github" / "workflows").is_dir():
            return "GitHub Actions"
        if (self.root / ".gitlab-ci.yml").is_file():
            return "GitLab CI"
        if (self.root / ".circleci").is_dir():
            return "CircleCI"
        return "None"

    def _detect_testing(self, dep_content: str) -> str:
        dep_lower = dep_content.lower()
        if "pytest" in dep_lower or (self.root / "pytest.ini").is_file():
            return "pytest"
        if (self.root / "tests").is_dir() or (self.root / "test").is_dir():
            return "unittest"
        return "None"

    def _check_health_checks(self) -> bool:
        for py_file in self.root.glob("**/*.py"):
            if py_file.name in ("health.py", "healthcheck.py"):
                return True
            try:
                txt = py_file.read_text(encoding="utf-8").lower()
                if "/health" in txt or "health_check" in txt or "healthcheck" in txt:
                    return True
            except Exception:
                pass
        return False

    def _check_production_settings(self) -> bool:
        if (self.root / "config" / "settings" / "production.py").is_file():
            return True
        for py_file in self.root.glob("**/settings/*.py"):
            if "prod" in py_file.name:
                return True
        return False

    def _check_linters(self) -> bool:
        pyproject = self.root / "pyproject.toml"
        if pyproject.is_file():
            try:
                txt = pyproject.read_text(encoding="utf-8").lower()
                if "[tool.ruff]" in txt or "[tool.black]" in txt or "[tool.flake8]" in txt:
                    return True
            except Exception:
                pass
        return (
            (self.root / ".ruff.toml").is_file()
            or (self.root / ".flake8").is_file()
            or (self.root / ".pylintrc").is_file()
        )

    def _calculate_maturity(self, profile: ProjectProfile) -> tuple[int, list[str]]:
        score = 0
        recs = []

        if profile.framework != "None":
            score += 20
        else:
            recs.append("Add backend framework configuration")

        if profile.has_lockfile:
            score += 15
        elif profile.package_manager != "pip":
            score += 10
        else:
            recs.append("Adopt a modern package manager with lockfile (uv or poetry)")

        if profile.testing_framework != "None":
            score += 15
        else:
            recs.append("Add testing framework (pytest)")

        if profile.docker:
            score += 10
        else:
            recs.append("Add Docker configuration")

        if profile.ci_cd != "None":
            score += 10
        else:
            recs.append("Add CI/CD workflow (GitHub Actions)")

        if profile.has_env_example or profile.env_config:
            score += 10
        else:
            recs.append("Improve environment configuration (add .env.example)")

        if profile.has_production_settings:
            score += 10
        else:
            recs.append("Add production settings module")

        if profile.has_health_check:
            score += 5
        else:
            recs.append("Add health check endpoint")

        if profile.has_linters:
            score += 5
        else:
            recs.append("Add security checks and linter configuration (ruff)")

        # Index recommendations 1..N
        indexed_recs = [f"[{i+1}] {rec}" for i, rec in enumerate(recs[:4])]
        return min(score, 100), indexed_recs
