import json
from pathlib import Path

from typer.testing import CliRunner

from okepy.cli.app import app
from okepy.core.inspector import ProjectInspector

runner = CliRunner()


def test_inspector_detects_fastapi_project(tmp_path: Path):
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(
        """
[project]
name = "fast-api-demo"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = [
    "fastapi>=0.110.0",
    "uvicorn>=0.28.0",
    "asyncpg>=0.29.0",
    "pyjwt>=2.8.0",
    "redis>=5.0.0",
    "pytest>=8.0.0",
]

[tool.uv]
dev-dependencies = []
""",
        encoding="utf-8",
    )
    (tmp_path / "uv.lock").touch()
    (tmp_path / "Dockerfile").touch()
    (tmp_path / ".env.example").touch()
    github_actions = tmp_path / ".github" / "workflows"
    github_actions.mkdir(parents=True)
    (github_actions / "ci.yml").touch()

    inspector = ProjectInspector(tmp_path)
    profile = inspector.inspect()

    assert profile.framework == "FastAPI"
    assert profile.package_manager == "uv"
    assert profile.has_lockfile is True
    assert profile.database == "PostgreSQL"
    assert profile.authentication == "JWT"
    assert profile.redis is True
    assert profile.docker is True
    assert profile.ci_cd == "GitHub Actions"
    assert profile.testing_framework == "pytest"
    assert profile.maturity_score >= 80


def test_inspector_detects_django_project(tmp_path: Path):
    (tmp_path / "manage.py").write_text("#!/usr/bin/env python", encoding="utf-8")
    reqs = tmp_path / "requirements.txt"
    reqs.write_text(
        "django>=5.0\npsycopg2-binary>=2.9\ncelery>=5.3\nredis>=5.0\n", encoding="utf-8"
    )
    (tmp_path / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")

    inspector = ProjectInspector(tmp_path)
    profile = inspector.inspect()

    assert profile.framework == "Django"
    assert profile.package_manager == "pip"
    assert profile.database == "PostgreSQL"
    assert profile.celery is True
    assert profile.redis is True
    assert profile.testing_framework == "pytest"


def test_cli_init_human_and_json_output(tmp_path: Path):
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "demo"\ndependencies = ["flask"]\n', encoding="utf-8"
    )

    result = runner.invoke(app, ["init", "--target", str(tmp_path)])
    assert result.exit_code == 0
    assert "Framework       Flask" in result.output
    assert "Project maturity:" in result.output

    result_json = runner.invoke(app, ["init", "--target", str(tmp_path), "--json"])
    assert result_json.exit_code == 0
    data = json.loads(result_json.output)
    assert data["framework"] == "Flask"
    assert data["project_name"] == tmp_path.name
