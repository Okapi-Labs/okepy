from pathlib import Path

from typer.testing import CliRunner

from okepy.cli.app import app
from okepy.core.installer import FeatureInstaller
from okepy.core.remover import FeatureRemover

runner = CliRunner()


def test_add_feature_and_idempotency(tmp_path: Path):
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "demo"\ndependencies = ["django"]\n', encoding="utf-8"
    )

    installer = FeatureInstaller(tmp_path)
    results = installer.install("docker")

    assert len(results) == 1
    assert results[0].status == "installed"
    assert (tmp_path / "Dockerfile").exists()
    assert (tmp_path / ".dockerignore").exists()

    # Second install should be idempotent
    results_2 = installer.install("docker")
    assert len(results_2) == 1
    assert results_2[0].status == "already_configured"


def test_add_feature_auto_includes_dependencies(tmp_path: Path):
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "demo"\ndependencies = ["django"]\n', encoding="utf-8"
    )

    installer = FeatureInstaller(tmp_path)
    results = installer.install("celery")

    # Celery depends on Redis, so both redis and celery should be installed
    installed_names = [r.feature_name for r in results]
    assert "redis" in installed_names
    assert "celery" in installed_names
    assert (tmp_path / "contrib" / "redis.py").exists()
    assert (tmp_path / "config" / "celery.py").exists()


def test_add_dry_run_does_not_modify_files(tmp_path: Path):
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "demo"\ndependencies = ["django"]\n', encoding="utf-8"
    )

    installer = FeatureInstaller(tmp_path, dry_run=True)
    results = installer.install("docker")

    assert len(results) == 1
    assert "[Dry-run]" in results[0].messages[0]
    assert not (tmp_path / "Dockerfile").exists()


def test_remove_feature(tmp_path: Path):
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "demo"\ndependencies = ["django"]\n', encoding="utf-8"
    )

    # First add docker
    installer = FeatureInstaller(tmp_path)
    installer.install("docker")
    assert (tmp_path / "Dockerfile").exists()

    # Then remove docker
    remover = FeatureRemover(tmp_path)
    res = remover.remove("docker")

    assert res.status == "removed"
    assert not (tmp_path / "Dockerfile").exists()


def test_remove_feature_dependency_warning(tmp_path: Path):
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "demo"\ndependencies = ["django"]\n', encoding="utf-8"
    )

    installer = FeatureInstaller(tmp_path)
    installer.install("celery")  # Installs redis and celery

    remover = FeatureRemover(tmp_path)
    ctx = remover._resolve_context()
    deps = remover.find_dependents("redis", ctx)

    assert any("celery" in dep.lower() for dep in deps)


def test_cli_add_and_remove_commands(tmp_path: Path):
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "demo"\ndependencies = ["django"]\n', encoding="utf-8"
    )

    # CLI add
    add_res = runner.invoke(app, ["add", "docker", "-t", str(tmp_path)])
    assert add_res.exit_code == 0
    assert (tmp_path / "Dockerfile").exists()

    # CLI remove
    rem_res = runner.invoke(app, ["remove", "docker", "-t", str(tmp_path), "--yes"])
    assert rem_res.exit_code == 0
    assert not (tmp_path / "Dockerfile").exists()
