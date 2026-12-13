# okepy check: rules reference

Each finding has a rule id. Use the ids to silence a finding (see [Ignoring findings](#ignoring-findings)).
The severity shown is the default. Some rules lower it automatically, for example in test files,
example files, docs, or for databases on `localhost`.

| Severity | Score penalty | Verdict effect |
|---|---|---|
| critical | −25 | block |
| high | −10 | block |
| medium | −4 | review |
| low | −1 | none (hidden unless `--verbose`) |

`okepy check` exits with code 1 when a finding is at or above `--fail-on` (default `high`),
and with code 2 on usage errors (missing folder, unknown git ref).

## secrets: keys and passwords in the code

| Rule | Severity | What it finds |
|---|---|---|
| `secrets/aws-secret-key` | critical | `aws_secret_access_key = <40 chars>` |
| `secrets/aws-access-key` | high | AWS access key IDs (`AKIA…`, `ASIA…`) |
| `secrets/github-token` | critical | `ghp_`, `gho_`, `ghs_`, `github_pat_` tokens |
| `secrets/anthropic-key` | critical | `sk-ant-…` keys |
| `secrets/openai-key` | critical | `sk-…`, `sk-proj-…` keys |
| `secrets/stripe-live-key` | critical | `sk_live_…`, `rk_live_…` |
| `secrets/slack-token` | critical | `xoxb-…` and other Slack tokens |
| `secrets/google-api-key` | high | `AIza…` keys |
| `secrets/private-key` | critical | `-----BEGIN … PRIVATE KEY-----` |
| `secrets/supabase-service-key` | critical | Supabase `service_role` JWTs |
| `secrets/database-url` | high | `postgres://user:password@host` with a real password (low for `localhost`; well-known defaults such as `postgres:postgres` are skipped) |
| `secrets/hardcoded-credential` | high | `SECRET_KEY = "…"`, `api_key="…"` and similar high-entropy literals |
| `secrets/env-file-committed` | critical / low | A `.env` file tracked by git. Critical if it holds real-looking secrets, low if it holds only placeholders. |
| `secrets/env-not-ignored` | high | A `.env` file exists outside git and `.gitignore` doesn't exclude it |

## agents: AI agent files

| Rule | Severity | What it finds |
|---|---|---|
| `agents/local-settings-committed` | high | `.claude/settings.local.json` (machine-local settings) tracked by git |
| `agents/mcp-config-secret` | high | Literal tokens in `.mcp.json`, `.cursor/mcp.json`, `.vscode/mcp.json`, `.claude/settings*.json`, `claude_desktop_config.json` |
| `agents/transcript-committed` | medium | Agent chat logs committed: `.specstory/history/`, `.aider.chat.history.md`, `.claude/**/*.jsonl`, `.codex/sessions/` |

## deps: dependency trust

Reads `pyproject.toml` (PEP 621, dependency groups, uv, Poetry) and `requirements*.txt`.
PyPI lookups are cached for 24 hours in `~/.cache/okepy/pypi` (set `OKEPY_CACHE_DIR` to move it).
`--offline` skips them.

| Rule | Severity | What it finds |
|---|---|---|
| `deps/not-on-pypi` | critical | A package that doesn't exist on PyPI, which is usually a name an agent invented (slopsquatting risk) |
| `deps/brand-new-package` | high | A package first published less than 30 days ago |
| `deps/typosquat` | high | A name one edit away from a popular package (`reqeusts`, `py-jwt`) |
| `deps/unpinned` | low | Unpinned dependencies with no lockfile |

Packages from a private index can be allowed:

```toml
[tool.okepy]
allow-packages = ["acme-internal-sdk"]
```

## config: production settings

| Rule | Severity | What it finds |
|---|---|---|
| `config/django-debug-on` | high | `DEBUG = True`, or an env lookup that defaults to `True` |
| `config/django-secret-key` | high | Hardcoded `SECRET_KEY`, or a hardcoded fallback |
| `config/django-allowed-hosts-any` | medium | `ALLOWED_HOSTS = ["*"]` |
| `config/django-insecure-cookies` | medium | Production settings without `SESSION_COOKIE_SECURE` / `CSRF_COOKIE_SECURE` |
| `config/drf-allow-any-default` | high | DRF `DEFAULT_PERMISSION_CLASSES` uses `AllowAny` |
| `config/drf-no-default-permission` | medium | DRF configured without `DEFAULT_PERMISSION_CLASSES` (falls back to `AllowAny`) |
| `config/cors-allow-all` | high / medium | CORS allows every origin (django-cors-headers, Starlette/FastAPI `CORSMiddleware`, Flask-CORS). High when credentials are allowed too. |
| `config/app-debug-on` | high / medium | `app.debug = True`, `app.config["DEBUG"] = True`, `app.run(debug=True)`, `FastAPI(debug=True)` |
| `config/flask-secret-key` | high | Hardcoded Flask `SECRET_KEY` / `secret_key`, or a hardcoded fallback |

Settings files for local, dev and test environments (`settings/local.py`, `dev.py`, `test.py`, …) and
test files are skipped.

## routes: who can call your endpoints

Built on the same route map as `okepy routes`. Paths that are public on purpose (login, logout,
sign-up, token, refresh, password reset, verify, webhooks, health checks, OAuth callbacks, docs) are skipped.

| Rule | Severity | What it finds |
|---|---|---|
| `routes/public-admin` | critical | An admin-looking path (`/admin`, `/internal`, `/staff`, `/manage`, …) with no login check |
| `routes/public-write` | high | A `POST`/`PUT`/`PATCH`/`DELETE` endpoint with no login check (and `csrf_exempt` Django views that accept any method) |
| `routes/admin-without-role-check` | medium | An admin-looking path that checks login but not an admin/staff/role/permission |
| `routes/public-signup` | low | A public `POST` to a `users`/`accounts` collection. Sign-up is fine, but check its input can't set roles. |
| `routes/lost-login` | critical | `--since` only: an endpoint that needed a login at the base ref and doesn't now |
| `routes/lost-role-check` | high | `--since` only: an endpoint that checked an admin role at the base ref and doesn't now |

The two `lost-…` rules compare the whole route map with the base ref, so they're reported even
when the route's own lines didn't change (for example, when a shared dependency stopped checking
the token).

## Ignoring findings

On the same line, or in a comment on its own line directly above it:

```python
app.run(debug=True)  # okepy: ignore[config/app-debug-on]

# okepy: ignore[secrets]  (test fixture)
FAKE_KEY = "AKIA..."
```

`# okepy: ignore` without brackets silences every rule on that line. A rule group such as
`secrets` matches every `secrets/…` rule.

For the whole project:

```toml
[tool.okepy]
ignore = ["deps/unpinned"]
```
