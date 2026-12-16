"""Skill Manager core module for okepy skill CLI commands."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import shutil


@dataclass
class SkillInfo:
    name: str
    description: str
    path: Path
    is_official: bool = True


# Supported agent targets and their standard skill install directory rules
# Resolution uses project root (local) or user home directory (global/agent-specific)
AGENT_ENV_TARGETS = ("claude", "cursor", "codex", "agents", "gemini")


class SkillManager:
    """Core manager for listing, displaying, finding, and installing agent skills."""

    def __init__(self, root_dir: Path | str | None = None) -> None:
        self.root = Path(root_dir or Path.cwd()).resolve()
        # Find bundled skills within package or repo workspace
        self.package_skills_dir = self._find_package_skills_dir()

    def _find_package_skills_dir(self) -> Path:
        # Search relative to package file or workspace root
        candidates = [
            Path(__file__).resolve().parent.parent.parent.parent / "skills",
            self.root / "skills",
            Path.cwd() / "skills",
        ]
        for candidate in candidates:
            if candidate.exists() and (candidate / "okepy").exists():
                return candidate
        # Fallback to skills in workspace root if created
        return self.root / "skills"

    def list_skills(self) -> list[SkillInfo]:
        """Return list of available skills in okepy."""
        skills: list[SkillInfo] = []
        if self.package_skills_dir.exists():
            for child in sorted(self.package_skills_dir.iterdir()):
                if child.is_dir() and (child / "SKILL.md").exists():
                    skills.append(
                        SkillInfo(
                            name=child.name,
                            description=self._extract_description(child / "SKILL.md"),
                            path=child,
                            is_official=True,
                        )
                    )
        if not skills:
            # Fallback official okepy skill metadata if directory not found
            skills.append(
                SkillInfo(
                    name="okepy",
                    description="Official okepy infrastructure skill",
                    path=self.package_skills_dir / "okepy",
                    is_official=True,
                )
            )
        return skills

    def _extract_description(self, skill_md: Path) -> str:
        try:
            content = skill_md.read_text(encoding="utf-8")
            for line in content.splitlines():
                if line.startswith("description:"):
                    return line.split(":", 1)[1].strip()
        except Exception:
            pass
        return "Official okepy Python backend infrastructure skill"

    def get_skill(self, name: str) -> SkillInfo | None:
        """Find a skill by name."""
        for skill in self.list_skills():
            if skill.name == name:
                return skill
        return None

    def resolve_install_paths(
        self,
        agent: str | None = None,
        global_install: bool = False,
        target_dir: Path | str | None = None,
    ) -> list[tuple[str, Path]]:
        """Determine target installation directories for specified or detected agent environments.

        Returns a list of (agent_name, destination_path) tuples.
        """
        targets: list[tuple[str, Path]] = []
        base_dir = Path(target_dir).resolve() if target_dir else self.root
        home = Path.home()

        selected_agents = [agent.lower()] if agent else self.detect_environments(base_dir)

        if not selected_agents:
            # Default to standard project-level .agents/skills if nothing detected
            selected_agents = ["agents"]

        for ag in selected_agents:
            if ag in ("agents", "gemini", "antigravity"):
                dest = (home / ".gemini" / "config" / "skills") if global_install else (base_dir / ".agents" / "skills")
            elif ag == "claude":
                dest = (home / ".claude" / "skills") if global_install else (base_dir / ".claude" / "skills")
            elif ag == "cursor":
                dest = (home / ".cursor" / "skills") if global_install else (base_dir / ".cursor" / "skills")
            elif ag == "codex":
                dest = (home / ".codex" / "skills") if global_install else (base_dir / ".codex" / "skills")
            else:
                dest = base_dir / f".{ag}" / "skills"
            targets.append((ag, dest))

        return targets

    def detect_environments(self, project_root: Path) -> list[str]:
        """Detect agent environments present in project or home directory."""
        detected = []
        home = Path.home()

        # Check project root indicators
        if (project_root / ".agents").exists() or (home / ".gemini").exists():
            detected.append("agents")
        if (project_root / ".claude").exists() or (home / ".claude").exists() or "CLAUDE_CODE" in os.environ:
            detected.append("claude")
        if (project_root / ".cursor").exists() or (home / ".cursor").exists():
            detected.append("cursor")
        if (project_root / ".codex").exists() or (home / ".codex").exists():
            detected.append("codex")

        # Deduplicate while preserving order
        res = []
        for d in detected:
            if d not in res:
                res.append(d)
        return res

    def install_skill(
        self,
        skill_name: str = "okepy",
        agent: str | None = None,
        global_install: bool = False,
        dry_run: bool = False,
        target_dir: Path | str | None = None,
    ) -> tuple[bool, list[str]]:
        """Install skill directory to appropriate agent locations.

        Returns (success, list_of_status_messages).
        """
        skill = self.get_skill(skill_name)
        if not skill or not skill.path.exists():
            return False, [f"Skill '{skill_name}' not found at {self.package_skills_dir / skill_name}"]

        install_targets = self.resolve_install_paths(agent, global_install, target_dir)
        messages = []

        for agent_name, dest_skills_dir in install_targets:
            target_skill_dir = dest_skills_dir / skill_name
            if dry_run:
                messages.append(f"[Dry-run] Would install skill '{skill_name}' ({agent_name}) to {target_skill_dir}")
            else:
                dest_skills_dir.mkdir(parents=True, exist_ok=True)
                if target_skill_dir.exists():
                    shutil.rmtree(target_skill_dir)
                shutil.copytree(skill.path, target_skill_dir)
                messages.append(f"✓ Installed skill '{skill_name}' ({agent_name}) to {target_skill_dir}")

        return True, messages
