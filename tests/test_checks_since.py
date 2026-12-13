"""Tests for `--since` diff mode."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from okepy.checks.git import GitError, changed_lines, parse_diff
from okepy.checks.runner import run_checks
from okepy.cli.app import app


def sh(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    sh(tmp_path, "init", "-q", "-b", "main")
    sh(tmp_path, "config", "user.email", "t@example.com")
    sh(tmp_path, "config", "user.name", "t")
    (tmp_path / "settings.py").write_text("INSTALLED_APPS = []\nDEBUG = True\n")
    sh(tmp_path, "add", "-A")
    sh(tmp_path, "commit", "-qm", "base")
    return tmp_path


def test_parse_diff():
    diff = "+++ b/a.py\n@@ -1,0 +2,3 @@\n+x\n+++ b/b.py\n@@ -5 +5 @@\n"
    assert parse_diff(diff) == {"a.py": {2, 3, 4}, "b.py": {5}}


def test_old_problems_are_hidden_new_ones_shown(repo: Path):
    report = run_checks(repo, offline=True, since="HEAD")
    assert report.findings == [] and report.since == "HEAD"

    (repo / "app.py").write_text("app.debug = True\n")  # untracked, new file
    with (repo / "settings.py").open("a") as fh:
        fh.write('ALLOWED_HOSTS = ["*"]\n')  # changed line in tracked file
    rules = {f.rule for f in run_checks(repo, offline=True, since="HEAD").findings}
    assert rules == {"config/app-debug-on", "config/django-allowed-hosts-any"}


def test_changed_lines_tracks_working_tree(repo: Path):
    with (repo / "settings.py").open("a") as fh:
        fh.write("X = 1\n")
    assert changed_lines(repo, "HEAD") == {"settings.py": {3}}


def test_bad_ref_and_non_repo(repo: Path, tmp_path_factory):
    with pytest.raises(GitError):
        changed_lines(repo, "does-not-exist")
    with pytest.raises(GitError):
        changed_lines(tmp_path_factory.mktemp("plain"), "HEAD")


def test_cli_bad_ref_exits_2(repo: Path):
    result = CliRunner().invoke(app, ["check", str(repo), "--since", "nope", "--offline"])
    assert result.exit_code == 2


def test_since_in_a_subfolder(repo: Path):
    sub = repo / "backend"
    sub.mkdir()
    (sub / "settings.py").write_text("INSTALLED_APPS = []\n")
    sh(repo, "add", "-A")
    sh(repo, "commit", "-qm", "sub")
    with (sub / "settings.py").open("a") as fh:
        fh.write("DEBUG = True\n")
    assert changed_lines(sub, "HEAD") == {"settings.py": {2}}
    rules = {f.rule for f in run_checks(sub, offline=True, since="HEAD").findings}
    assert rules == {"config/django-debug-on"}
