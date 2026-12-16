from pathlib import Path

from typer.testing import CliRunner

from okepy.cli.app import app
from okepy.core.context_gen import MARKER, ContextGenerator

runner = CliRunner()


def test_context_generator_content(tmp_path: Path):
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "demo-app"\ndependencies = ["fastapi", "uvicorn"]\n',
        encoding="utf-8",
    )

    gen = ContextGenerator(tmp_path)
    success, msg = gen.write_context_file("agents", force=False, dry_run=False)

    assert success is True
    target = tmp_path / "AGENTS.md"
    assert target.exists()
    content = target.read_text(encoding="utf-8")
    assert MARKER in content
    assert "FastAPI" in content
    assert "Guidelines & Safe Modification Rules" in content


def test_context_dry_run_does_not_modify_disk(tmp_path: Path):
    gen = ContextGenerator(tmp_path)
    success, msg = gen.write_context_file("claude", force=False, dry_run=True)

    assert success is True
    assert "[Dry-run]" in msg
    assert not (tmp_path / "CLAUDE.md").exists()


def test_context_refuses_overwriting_manually_edited_files(tmp_path: Path):
    target = tmp_path / "AGENTS.md"
    target.write_text("# My Custom Agent Rules\nDo not change this.", encoding="utf-8")

    gen = ContextGenerator(tmp_path)
    success, msg = gen.write_context_file("agents", force=False, dry_run=False)

    assert success is False
    assert "manually edited" in msg
    assert target.read_text(encoding="utf-8") == "# My Custom Agent Rules\nDo not change this."

    # Overwrite with force flag
    success_force, msg_force = gen.write_context_file("agents", force=True, dry_run=False)
    assert success_force is True
    assert MARKER in target.read_text(encoding="utf-8")


def test_cli_context_command_options(tmp_path: Path):
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "demo"\ndependencies = ["django"]\n', encoding="utf-8"
    )

    # test --agent cursor
    res_cursor = runner.invoke(app, ["context", "--agent", "cursor", "-t", str(tmp_path)])
    assert res_cursor.exit_code == 0
    assert (tmp_path / ".cursor" / "rules" / "okepy.mdc").exists()

    # test --agent all
    res_all = runner.invoke(app, ["context", "--agent", "all", "-t", str(tmp_path), "--force"])
    assert res_all.exit_code == 0
    assert (tmp_path / "AGENTS.md").exists()
    assert (tmp_path / "CLAUDE.md").exists()
    assert (tmp_path / ".codex" / "instructions.md").exists()
