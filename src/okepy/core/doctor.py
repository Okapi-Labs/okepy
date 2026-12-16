"""Diagnostic and auto-remediation engine for okepy doctor.

Inspects project health, identifies fixable issues (low-risk, deterministic) vs
non-fixable issues (high-risk, dangerous), and applies safe fixes with confirmation
and dry-run support.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from okepy.core.inspector import ProjectInspector


@dataclass
class DiagnosticCheck:
    check_id: str
    title: str
    status: str  # "ok" or "issue"
    detail: str
    is_fixable: bool = False
    risk_level: str = "low"  # "low" or "high"
    fix_description: str = ""


@dataclass
class DoctorReport:
    project_dir: Path
    checks: list[DiagnosticCheck] = field(default_factory=list)

    @property
    def issues(self) -> list[DiagnosticCheck]:
        return [c for c in self.checks if c.status == "issue"]

    @property
    def fixable_issues(self) -> list[DiagnosticCheck]:
        return [c for c in self.issues if c.is_fixable and c.risk_level == "low"]

    @property
    def non_fixable_issues(self) -> list[DiagnosticCheck]:
        return [c for c in self.issues if not c.is_fixable or c.risk_level == "high"]


class DoctorEngine:
    """Runs project diagnostics and offers safe automatic remediation."""

    def __init__(self, target_dir: Path | str | None = None) -> None:
        self.root = Path(target_dir or Path.cwd()).resolve()

    def diagnose(self) -> DoctorReport:
        inspector = ProjectInspector(self.root)
        profile = inspector.inspect()
        report = DoctorReport(project_dir=self.root)

        # Check 1: .gitignore
        gitignore = self.root / ".gitignore"
        if not gitignore.exists() or ".venv" not in gitignore.read_text(encoding="utf-8", errors="ignore"):
            report.checks.append(
                DiagnosticCheck(
                    check_id="gitignore",
                    title="Missing standard .gitignore entries",
                    status="issue",
                    detail=".gitignore is missing or does not exclude .venv / .env files.",
                    is_fixable=True,
                    risk_level="low",
                    fix_description="Create or update .gitignore with Python backend defaults (.venv, .env, __pycache__).",
                )
            )
        else:
            report.checks.append(
                DiagnosticCheck(
                    check_id="gitignore",
                    title="Gitignore configuration",
                    status="ok",
                    detail=".gitignore exists with standard python exclusions.",
                )
            )

        # Check 2: .env.example
        env_example = self.root / ".env.example"
        if not env_example.exists():
            report.checks.append(
                DiagnosticCheck(
                    check_id="env_example",
                    title="Missing .env.example configuration file",
                    status="issue",
                    detail="No .env.example template file found in project root.",
                    is_fixable=True,
                    risk_level="low",
                    fix_description="Create .env.example with standard environment variable placeholders.",
                )
            )
        else:
            report.checks.append(
                DiagnosticCheck(
                    check_id="env_example",
                    title="Environment template configuration",
                    status="ok",
                    detail=".env.example template exists.",
                )
            )

        # Check 3: Health check endpoint/boilerplate
        if not profile.has_health_check:
            report.checks.append(
                DiagnosticCheck(
                    check_id="health_check",
                    title="Missing healthcheck boilerplate",
                    status="issue",
                    detail="No health check module or endpoint detected.",
                    is_fixable=True,
                    risk_level="low",
                    fix_description="Create contrib/health.py healthcheck boilerplate.",
                )
            )
        else:
            report.checks.append(
                DiagnosticCheck(
                    check_id="health_check",
                    title="Health check endpoint",
                    status="ok",
                    detail="Health check module/endpoint detected.",
                )
            )

        # Check 4: Testing configuration
        pytest_ini = self.root / "pytest.ini"
        pyproject = self.root / "pyproject.toml"
        has_pytest_cfg = pytest_ini.exists() or (
            pyproject.exists() and "[tool.pytest" in pyproject.read_text(encoding="utf-8", errors="ignore")
        )
        if not has_pytest_cfg:
            report.checks.append(
                DiagnosticCheck(
                    check_id="test_config",
                    title="Missing test configuration (pytest.ini)",
                    status="issue",
                    detail="pytest configuration is missing.",
                    is_fixable=True,
                    risk_level="low",
                    fix_description="Create pytest.ini with default test directory configuration.",
                )
            )
        else:
            report.checks.append(
                DiagnosticCheck(
                    check_id="test_config",
                    title="Test configuration",
                    status="ok",
                    detail="pytest configuration found.",
                )
            )

        # Check 5: Logging configuration
        logging_file = self.root / "contrib" / "logging.py"
        if not logging_file.exists() and not any(self.root.glob("**/logging*.py")):
            report.checks.append(
                DiagnosticCheck(
                    check_id="logging_config",
                    title="Missing structured logging configuration",
                    status="issue",
                    detail="Structured logging configuration missing.",
                    is_fixable=True,
                    risk_level="low",
                    fix_description="Create contrib/logging.py with structured JSON logging helper.",
                )
            )
        else:
            report.checks.append(
                DiagnosticCheck(
                    check_id="logging_config",
                    title="Logging configuration",
                    status="ok",
                    detail="Logging configuration found.",
                )
            )

        # Check 6: Secret key / production safety check (Dangerous / High Risk - Never auto-fix!)
        env_file = self.root / ".env"
        if env_file.exists():
            txt = env_file.read_text(encoding="utf-8", errors="ignore")
            if "SECRET_KEY=secret" in txt or "SECRET_KEY=change-me" in txt:
                report.checks.append(
                    DiagnosticCheck(
                        check_id="secret_key_risk",
                        title="Insecure default SECRET_KEY in .env",
                        status="issue",
                        detail="Production secret key is using a weak or default string.",
                        is_fixable=False,
                        risk_level="high",
                        fix_description="Requires manual developer update. Refusing automatic modification of production credentials.",
                    )
                )

        return report

    def apply_fixes(self, report: DoctorReport, dry_run: bool = False) -> list[str]:
        actions = []
        for check in report.fixable_issues:
            if check.check_id == "gitignore":
                target = self.root / ".gitignore"
                actions.append("Create/update .gitignore with standard Python exclusions")
                if not dry_run:
                    existing = target.read_text(encoding="utf-8") if target.exists() else ""
                    additions = [".venv/", ".env", "__pycache__/", "*.pyc", ".pytest_cache/"]
                    new_lines = [line for line in additions if line not in existing]
                    if new_lines:
                        content = existing.rstrip() + "\n" + "\n".join(new_lines) + "\n"
                        target.write_text(content.lstrip(), encoding="utf-8")

            elif check.check_id == "env_example":
                target = self.root / ".env.example"
                actions.append("Create .env.example template file")
                if not dry_run:
                    target.write_text(
                        "# Environment variables template\nDEBUG=True\nSECRET_KEY=dev-secret-change-in-prod\nDATABASE_URL=sqlite:///db.sqlite3\n",
                        encoding="utf-8",
                    )

            elif check.check_id == "health_check":
                contrib = self.root / "contrib"
                target = contrib / "health.py"
                actions.append("Create contrib/health.py healthcheck boilerplate")
                if not dry_run:
                    contrib.mkdir(parents=True, exist_ok=True)
                    target.write_text(
                        '"""Healthcheck endpoint helper."""\n\ndef health_check():\n    return {"status": "ok"}\n',
                        encoding="utf-8",
                    )

            elif check.check_id == "test_config":
                target = self.root / "pytest.ini"
                actions.append("Create pytest.ini with standard test paths")
                if not dry_run:
                    target.write_text("[pytest]\ntestpaths = tests\npython_files = test_*.py\n", encoding="utf-8")

            elif check.check_id == "logging_config":
                contrib = self.root / "contrib"
                target = contrib / "logging.py"
                actions.append("Create contrib/logging.py structured logging configuration")
                if not dry_run:
                    contrib.mkdir(parents=True, exist_ok=True)
                    target.write_text(
                        '"""Structured logging helper."""\nimport logging\n\ndef setup_logging():\n    logging.basicConfig(level=logging.INFO)\n',
                        encoding="utf-8",
                    )

        return actions
