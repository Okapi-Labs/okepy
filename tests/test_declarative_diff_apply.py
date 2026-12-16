import json
from pathlib import Path

from typer.testing import CliRunner

from okepy.cli.app import app
from okepy.core.declarative import OkepyYamlConfig, parse_okepy_yaml
from okepy.core.reconciler import StateReconciler

runner = CliRunner()


def test_parse_okepy_yaml(tmp_path: Path):
    yaml_content = """project:
  name: test-app
  framework: django

database:
  engine: postgres

infrastructure:
  redis: true
  docker: true
"""
    file_path = tmp_path / "okepy.yaml"
    file_path.write_text(yaml_content, encoding="utf-8")

    cfg = parse_okepy_yaml(file_path)
    assert cfg.project.name == "test-app"
    assert cfg.project.framework == "django"
    assert cfg.database.engine == "postgres"
    assert cfg.infrastructure.redis is True
    assert cfg.infrastructure.docker is True

    desired = cfg.extract_desired_features()
    assert "postgres" in desired
    assert "redis" in desired
    assert "docker" in desired


def test_reconciler_compute_diff(tmp_path: Path):
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "test-app"\ndependencies = ["django"]\n', encoding="utf-8"
    )
    yaml_content = """project:
  name: test-app
  framework: django

infrastructure:
  docker: true
"""
    (tmp_path / "okepy.yaml").write_text(yaml_content, encoding="utf-8")

    reconciler = StateReconciler(tmp_path)
    diff = reconciler.compute_diff()

    assert not diff.is_in_sync
    assert "docker" in diff.added_features


def test_cli_diff_and_apply_commands(tmp_path: Path):
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "test-app"\ndependencies = ["django"]\n', encoding="utf-8"
    )
    yaml_content = """project:
  name: test-app
  framework: django

infrastructure:
  docker: true
"""
    (tmp_path / "okepy.yaml").write_text(yaml_content, encoding="utf-8")

    # CLI diff
    res_diff = runner.invoke(app, ["diff", "-t", str(tmp_path)])
    assert res_diff.exit_code == 0
    assert "+ docker" in res_diff.output

    # CLI diff --json
    res_json = runner.invoke(app, ["diff", "-t", str(tmp_path), "--json"])
    assert res_json.exit_code == 0
    data = json.loads(res_json.output)
    assert "docker" in data["added_features"]

    # CLI apply --dry-run
    res_dry = runner.invoke(app, ["apply", "-t", str(tmp_path), "--dry-run"])
    assert res_dry.exit_code == 0
    assert "Dry-run mode" in res_dry.output
    assert not (tmp_path / "Dockerfile").exists()

    # CLI apply
    res_apply = runner.invoke(app, ["apply", "-t", str(tmp_path), "--yes"])
    assert res_apply.exit_code == 0
    assert (tmp_path / "Dockerfile").exists()

    # Re-running apply is idempotent
    res_apply2 = runner.invoke(app, ["apply", "-t", str(tmp_path), "--yes"])
    assert res_apply2.exit_code == 0
    assert "already in sync" in res_apply2.output
