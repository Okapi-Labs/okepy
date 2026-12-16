"""End-to-end integration tests for FastAPI project generation."""

from pathlib import Path

from okepy.core.config import Database, Framework, ProjectConfig, ProjectType
from okepy.core.context import build_context
from okepy.core.generator import Generator
from okepy.frameworks.fastapi import FastAPIFramework


def test_fastapi_project_scaffolding(tmp_path: Path):
    cfg = ProjectConfig(
        name="my_fastapi_app",
        project_type=ProjectType.API,
        framework=Framework.FASTAPI,
        database=Database.POSTGRESQL,
    )
    ctx = build_context(cfg, base_dir=tmp_path)
    gen = Generator(ctx, skip_environment_setup=True)
    gen.generate()

    root = ctx.project_dir
    assert (root / "app" / "main.py").exists()
    assert (root / "app" / "core" / "config.py").exists()
    assert (root / "app" / "db" / "session.py").exists()
    assert (root / "app" / "api" / "v1" / "router.py").exists()
    assert (root / "app" / "api" / "v1" / "health.py").exists()
    assert (root / "pyproject.toml").exists()
    assert (root / "requirements.txt").exists()
    assert (root / ".env").exists()
    assert (root / "tests" / "test_health.py").exists()

    reqs = (root / "requirements.txt").read_text(encoding="utf-8")
    assert "fastapi" in reqs
    assert "uvicorn" in reqs
    assert "asyncpg" in reqs

    main_py = (root / "app" / "main.py").read_text(encoding="utf-8")
    assert "FastAPI" in main_py
    assert "api_router" in main_py
