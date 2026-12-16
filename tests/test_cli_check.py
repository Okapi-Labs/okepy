"""CLI tests for `okepy check`."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from okepy.checks.models import Severity
from okepy.cli.app import app
from okepy.cli.commands.check import FailOn, should_fail

runner = CliRunner()

LEAKY = 'import os\nINSTALLED_APPS = []\nDEBUG = True\nSECRET_KEY = "django-insecure-x"\n'


def test_should_fail_threshold():
    assert should_fail([Severity.HIGH], FailOn.high)
    assert not should_fail([Severity.MEDIUM], FailOn.high)
    assert should_fail([Severity.MEDIUM], FailOn.medium)
    assert not should_fail([Severity.CRITICAL], FailOn.never)


def test_check_clean_project_exits_zero(tmp_path: Path):
    (tmp_path / "main.py").write_text("print('ok')\n")
    result = runner.invoke(app, ["check", str(tmp_path), "--offline"])
    assert result.exit_code == 0, result.output
    assert "Ready to ship" in result.output


def test_check_blocks_on_problems(tmp_path: Path):
    (tmp_path / "settings.py").write_text(LEAKY)
    result = runner.invoke(app, ["check", str(tmp_path), "--offline"])
    assert result.exit_code == 1
    assert "Don't ship yet" in result.output
    assert "DEBUG is on" in result.output


def test_fail_on_never(tmp_path: Path):
    (tmp_path / "settings.py").write_text(LEAKY)
    result = runner.invoke(app, ["check", str(tmp_path), "--offline", "--fail-on", "never"])
    assert result.exit_code == 0


def test_missing_folder(tmp_path: Path):
    result = runner.invoke(app, ["check", str(tmp_path / "nope")])
    assert result.exit_code == 2


def test_json_output(tmp_path: Path):
    import json

    (tmp_path / "settings.py").write_text(LEAKY)
    result = runner.invoke(app, ["check", str(tmp_path), "--offline", "--json"])
    data = json.loads(result.output)
    assert data["verdict"] == "block"
    assert {"config/django-debug-on", "config/django-secret-key"} <= {
        f["rule"] for f in data["findings"]
    }
    assert data["findings"][0]["severity"] in {"critical", "high"}


def test_fix_prompt_output(tmp_path: Path):
    (tmp_path / "settings.py").write_text(LEAKY)
    result = runner.invoke(app, ["check", str(tmp_path), "--offline", "--fix-prompt"])
    out = result.output
    assert "## 1. [HIGH]" in out
    assert "Never print, log, copy or move secret values" in out
    assert "settings.py:" in out
    assert "\x1b[" not in out  # plain text, safe to pipe


def test_fix_prompt_when_clean(tmp_path: Path):
    result = runner.invoke(app, ["check", str(tmp_path), "--offline", "--fix-prompt"])
    assert "nothing to fix" in result.output
