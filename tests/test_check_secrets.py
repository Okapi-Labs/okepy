"""Tests for the secrets pack."""

from __future__ import annotations

from pathlib import Path

from okepy.checks import CheckContext
from okepy.checks.packs.secrets import SecretsCheck, mask, scan_text

# Built at runtime so this test file itself doesn't look like it holds real keys.
AWS = "AKIA" + "Z7Q2" * 4
OPENAI = "sk-proj-" + "aB3dE5fG7hJ9kL1mN3pQ5rS7tU9vW1xY3z"
GH = "ghp_" + "a1B2c3D4e5F6g7H8i9J0" * 2


def rules(text: str, path: str = "app/settings.py") -> list[str]:
    return [f.rule for f in scan_text(text, path)]


def test_detects_known_token_formats():
    assert rules(f'AWS_KEY = "{AWS}"') == ["secrets/aws-access-key"]
    assert rules(f'client = OpenAI(api_key="{OPENAI}")') == ["secrets/openai-key"]
    assert rules(f"token: {GH}") == ["secrets/github-token"]
    assert rules("-----BEGIN RSA PRIVATE KEY-----") == ["secrets/private-key"]


def test_detects_database_url_with_password():
    assert rules('DATABASE_URL = "postgres://admin:Sup3rS3cret9@db.example.io:5432/app"') == [
        "secrets/database-url"
    ]


def test_ignores_env_lookups_and_placeholders():
    assert rules('SECRET_KEY = os.environ["SECRET_KEY"]') == []
    assert rules('SECRET_KEY = "change-me-in-production"') == []
    assert rules('DATABASE_URL = "postgres://user:${DB_PASSWORD}@db/app"') == []
    assert rules('password = "password"') == []


def test_detects_hardcoded_high_entropy_secret():
    assert rules('SECRET_KEY = "k9#Lm2!xQv8@Zr4$Tw7&Yp1"') == ["secrets/hardcoded-credential"]


def test_example_files_are_downgraded():
    findings = scan_text(f"AWS_KEY={AWS}", ".env.example")
    assert findings and findings[0].severity.value == "medium"


def test_mask_never_shows_full_secret():
    masked = mask(AWS)
    assert AWS not in masked and masked.startswith("AKIA")


def test_check_scans_project(tmp_path: Path):
    (tmp_path / "config.py").write_text(f'KEY = "{AWS}"\n')
    findings = SecretsCheck().run(CheckContext(root=tmp_path))
    assert [(f.file, f.line) for f in findings] == [("config.py", 1)]
    assert AWS not in findings[0].title
