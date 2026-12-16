"""FastAPI framework adapter.

Provides full project scaffolding and feature wiring for FastAPI backend projects.
"""

from __future__ import annotations

from pathlib import Path

from okepy.core.config import ProjectType
from okepy.core.context import ProjectContext
from okepy.core.framework import Framework
from okepy.utils.files import copy_file, write_text
from okepy.utils.templating import render_template


def _mkdir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


class FastAPIFramework(Framework):
    name = "fastapi"
    label = "FastAPI"

    def base_dependencies(self, context: ProjectContext | None = None) -> list[str]:
        deps = ["fastapi", "uvicorn[standard]", "pydantic", "pydantic-settings", "python-dotenv"]
        if context:
            if context.config.database.value == "postgresql":
                deps.extend(["sqlalchemy", "asyncpg", "psycopg2-binary", "alembic"])
            elif context.config.database.value == "mysql":
                deps.extend(["sqlalchemy", "aiomysql", "pymysql", "alembic"])
            elif context.config.database.value == "sqlite":
                deps.extend(["sqlalchemy", "aiosqlite", "alembic"])

            if context.feature_enabled("auth") or context.feature_enabled("jwt"):
                deps.extend(["python-jose[cryptography]", "passlib[bcrypt]"])
            if context.feature_enabled("redis"):
                deps.append("redis")
            if context.feature_enabled("celery"):
                deps.append("celery")
        return deps

    def _render(self, template_name: str, target_file: Path, context: dict) -> None:
        content = render_template(template_name, context)
        write_text(target_file, content)

    def scaffold(self, context: ProjectContext) -> None:
        project_dir = context.project_dir
        cfg = context.config

        _labels = {
            "postgresql": "PostgreSQL",
            "mysql": "MySQL",
            "sqlite": "SQLite",
        }

        ctx = {
            "package_name": context.package_name,
            "project_name": context.name,
            "project_type": cfg.project_type.value,
            "database": cfg.database.value,
            "database_label": _labels.get(cfg.database.value, cfg.database.value),
            "framework": "fastapi",
            "framework_label": "FastAPI",
            "auth_enabled": context.feature_enabled("auth") or context.feature_enabled("jwt"),
            "redis_enabled": context.feature_enabled("redis"),
            "celery_enabled": context.feature_enabled("celery"),
            "base_deps": self.base_dependencies(context),
        }

        _mkdir(project_dir / "app")
        _mkdir(project_dir / "app" / "api" / "v1")
        _mkdir(project_dir / "app" / "core")
        _mkdir(project_dir / "app" / "db")
        _mkdir(project_dir / "app" / "models")
        _mkdir(project_dir / "app" / "schemas")
        _mkdir(project_dir / "tests")

        # Top-level config
        self._render("fastapi/pyproject.toml.jinja", project_dir / "pyproject.toml", ctx)
        self._render("fastapi/requirements.txt.jinja", project_dir / "requirements.txt", ctx)
        self._render("fastapi/env.example.jinja", project_dir / ".env.example", ctx)
        write_text(project_dir / ".env", (project_dir / ".env.example").read_text(encoding="utf-8"))
        self._gitignore(project_dir)

        # App module
        self._render("fastapi/app/__init__.py.jinja", project_dir / "app" / "__init__.py", ctx)
        self._render("fastapi/app/main.py.jinja", project_dir / "app" / "main.py", ctx)
        self._render("fastapi/app/core/config.py.jinja", project_dir / "app" / "core" / "config.py", ctx)

        # Database & models
        self._render("fastapi/app/db/session.py.jinja", project_dir / "app" / "db" / "session.py", ctx)
        self._render("fastapi/app/models/base.py.jinja", project_dir / "app" / "models" / "base.py", ctx)

        # API Router
        self._render("fastapi/app/api/__init__.py.jinja", project_dir / "app" / "api" / "__init__.py", ctx)
        self._render("fastapi/app/api/v1/__init__.py.jinja", project_dir / "app" / "api" / "v1" / "__init__.py", ctx)
        self._render("fastapi/app/api/v1/router.py.jinja", project_dir / "app" / "api" / "v1" / "router.py", ctx)
        self._render("fastapi/app/api/v1/health.py.jinja", project_dir / "app" / "api" / "v1" / "health.py", ctx)

        # Tests
        self._render("fastapi/tests/conftest.py.jinja", project_dir / "tests" / "conftest.py", ctx)
        self._render("fastapi/tests/test_health.py.jinja", project_dir / "tests" / "test_health.py", ctx)

    def wire(self, context: ProjectContext) -> None:
        """Wire enabled features into FastAPI project codebase."""
        # Wiring features handled via feature adapters or template flags during scaffolding
        pass

    def _gitignore(self, project_dir: Path) -> None:
        content = """# Python
__pycache__/
*.py[cod]
*$py.class
*.so
.Python
env/
venv/
.venv/
ENV/
build/
devel/
dist/
*.egg-info/

# Environment
.env
!.env.example

# IDE
.idea/
.vscode/

# Testing / Coverage
.pytest_cache/
.coverage
htmlcov/
"""
        write_text(project_dir / ".gitignore", content)
