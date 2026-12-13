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
    # okepy: ignore[secrets]  (test fixture)
    assert rules("-----BEGIN RSA PRIVATE KEY-----") == ["secrets/private-key"]


def test_detects_database_url_with_password():
    # okepy: ignore[secrets]  (test fixture)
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


def test_real_world_false_positives_are_ignored():
    # Seen in popular open-source FastAPI / Django projects.
    assert rules('    tokenUrl=f"{settings.API_V1_STR}/login/access-token"') == []
    assert rules('GOOGLE_ACCESS_TOKEN_OBTAIN_URL = "https://oauth2.googleapis.com/token"') == []
    assert rules('EMAIL_PASSWORD = "email_password"') == []
    assert (
        rules('BROKER = env("CELERY_BROKER_URL", default="amqp://guest:guest@localhost//")') == []
    )
    assert rules("      - DATABASE_URL=postgres://postgres:postgres@db:5432/app") == []
    assert rules('"token": "eyJhbGciOi.eyJ1c2VyIjoxfQ.abc123XYZdef456"', "README.md") == []


def test_local_db_password_is_low_and_remote_is_high():
    # okepy: ignore[secrets]  (test fixture)
    local = scan_text('URL = "postgres://app:Xk92jfL0qp@localhost/app"', "app/db.py")
    # okepy: ignore[secrets]  (test fixture)
    remote = scan_text('URL = "postgres://app:Xk92jfL0qp@prod.db.io/app"', "app/db.py")
    assert local[0].severity.value == "low" and remote[0].severity.value == "high"


def test_aws_key_id_vs_secret():
    secret = "aws_secret_access_key = " + "wJalrXUtnFEMI/K7MDENG/bPxRfiCY" + "Z9a8b7c6d5"
    assert rules(secret) == ["secrets/aws-secret-key"]
    found = scan_text(f'"{AWS}"', "app/s3.py")
    assert found[0].severity.value == "high"


def test_fake_keys_in_tests_are_downgraded():
    found = scan_text(f'KEY = "{GH}"', "tests/test_api.py")
    assert found[0].severity.value == "medium"
