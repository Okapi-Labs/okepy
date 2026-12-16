from pathlib import Path
from typer.testing import CliRunner

from okepy.cli.app import app
from okepy.core.skill_manager import SkillManager

runner = CliRunner()


def test_okepy_skill_structure_and_files():
    skill_dir = Path("skills/okepy")
    assert skill_dir.exists() and skill_dir.is_dir()

    skill_md = skill_dir / "SKILL.md"
    assert skill_md.exists()
    content = skill_md.read_text(encoding="utf-8")
    assert "name: okepy" in content
    assert "description:" in content
    assert "okepy create" in content
    assert "okepy doctor" in content
    assert "okepy init" in content
    assert "okepy add" in content
    assert "okepy diff" in content
    assert "okepy apply" in content
    assert "okepy context" in content

    refs_dir = skill_dir / "references"
    assert refs_dir.exists() and refs_dir.is_dir()
    assert (refs_dir / "overview.md").exists()
    assert (refs_dir / "detection-scaffolding.md").exists()
    assert (refs_dir / "feature-management.md").exists()
    assert (refs_dir / "declarative-state.md").exists()
    assert (refs_dir / "health-doctor.md").exists()
    assert (refs_dir / "agent-safety-verification.md").exists()


def test_skill_manager_list_and_get():
    manager = SkillManager()
    skills = manager.list_skills()
    assert any(s.name == "okepy" for s in skills)

    skill = manager.get_skill("okepy")
    assert skill is not None
    assert skill.name == "okepy"
    assert skill.path.exists()


def test_cli_skill_list():
    res = runner.invoke(app, ["skill", "list"])
    assert res.exit_code == 0
    assert "Available skills:" in res.stdout
    assert "okepy" in res.stdout


def test_cli_skill_show():
    res = runner.invoke(app, ["skill", "show", "okepy"])
    assert res.exit_code == 0
    assert "Skill: okepy" in res.stdout
    assert "# okepy Skill: Deterministic Python Backend Infrastructure" in res.stdout


def test_cli_skill_path():
    res = runner.invoke(app, ["skill", "path", "okepy"])
    assert res.exit_code == 0
    assert "skills/okepy" in res.stdout


def test_cli_skill_install_dry_run(tmp_path: Path):
    res = runner.invoke(app, ["skill", "install", "okepy", "--agent", "claude", "--dry-run", "-t", str(tmp_path)])
    assert res.exit_code == 0
    assert "[Dry-run]" in res.stdout
    assert "Would install skill 'okepy' (claude)" in res.stdout
    assert str(tmp_path) in res.stdout.replace("\n", "")
    assert not (tmp_path / ".claude" / "skills" / "okepy").exists()


def test_cli_skill_install_execution(tmp_path: Path):
    res = runner.invoke(app, ["skill", "install", "okepy", "--agent", "cursor", "-t", str(tmp_path)])
    assert res.exit_code == 0
    assert "✓ Installed skill 'okepy' (cursor)" in res.stdout

    installed_skill = tmp_path / ".cursor" / "skills" / "okepy"
    assert installed_skill.exists()
    assert (installed_skill / "SKILL.md").exists()
    assert (installed_skill / "references" / "overview.md").exists()
