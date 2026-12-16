from pathlib import Path

from typer.testing import CliRunner

from okepy.cli.app import app
from okepy.core.doctor import DoctorEngine

runner = CliRunner()


def test_doctor_diagnoses_issues(tmp_path: Path):
    engine = DoctorEngine(tmp_path)
    report = engine.diagnose()

    check_ids = [c.check_id for c in report.issues]
    assert "gitignore" in check_ids
    assert "env_example" in check_ids
    assert "health_check" in check_ids
    assert "test_config" in check_ids


def test_doctor_applies_safe_fixes(tmp_path: Path):
    engine = DoctorEngine(tmp_path)
    report = engine.diagnose()
    actions = engine.apply_fixes(report, dry_run=False)

    assert len(actions) > 0
    assert (tmp_path / ".gitignore").exists()
    assert (tmp_path / ".env.example").exists()
    assert (tmp_path / "contrib" / "health.py").exists()
    assert (tmp_path / "pytest.ini").exists()
    assert (tmp_path / "contrib" / "logging.py").exists()


def test_doctor_dry_run_does_not_modify_disk(tmp_path: Path):
    engine = DoctorEngine(tmp_path)
    report = engine.diagnose()
    actions = engine.apply_fixes(report, dry_run=True)

    assert len(actions) > 0
    assert not (tmp_path / ".gitignore").exists()
    assert not (tmp_path / ".env.example").exists()
    assert not (tmp_path / "contrib" / "health.py").exists()


def test_doctor_refuses_dangerous_fixes(tmp_path: Path):
    env_file = tmp_path / ".env"
    env_file.write_text("DEBUG=True\nSECRET_KEY=change-me\n", encoding="utf-8")

    engine = DoctorEngine(tmp_path)
    report = engine.diagnose()

    high_risk = report.non_fixable_issues
    assert any(c.check_id == "secret_key_risk" for c in high_risk)

    engine.apply_fixes(report, dry_run=False)
    # The dangerous .env file content must NOT be automatically deleted or overwritten!
    assert env_file.read_text(encoding="utf-8") == "DEBUG=True\nSECRET_KEY=change-me\n"


def test_doctor_repeated_execution_is_idempotent(tmp_path: Path):
    engine = DoctorEngine(tmp_path)

    # First run fixes issues
    report1 = engine.diagnose()
    engine.apply_fixes(report1, dry_run=False)

    # Second run should find no fixable issues
    report2 = engine.diagnose()
    assert len(report2.fixable_issues) == 0


def test_cli_doctor_fix_command(tmp_path: Path):
    res = runner.invoke(app, ["doctor", "--fix", "-t", str(tmp_path), "--yes"])
    assert res.exit_code == 0
    assert "Successfully applied safe doctor remediations" in res.output
    assert (tmp_path / ".gitignore").exists()
