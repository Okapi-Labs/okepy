<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10%2B-blue" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/License-MIT-green" alt="MIT License">
  <img src="https://img.shields.io/badge/Framework-Django-success" alt="Django">
  <img src="https://img.shields.io/badge/Framework-FastAPI-informational" alt="FastAPI">
  <img src="https://img.shields.io/badge/Framework-Flask-lightgrey" alt="Flask">
</p>

# okepy

**Catch the mistakes your AI coding agent made in your Python backend, before you ship.**

```bash
uvx okepy check
```

Agents write Django, FastAPI and Flask code fast. They also hardcode API keys, commit `.env` files,
install packages that don't exist, turn on `DEBUG` and open CORS to every website. okepy finds these
in seconds, explains each one in plain language, and gives you a fix list you can hand straight back
to your agent.

```text
 CRITICAL  `fastapi-jwt-easy-auth` does not exist on PyPI  requirements.txt:4
   why  AI agents often invent package names. Attackers register those names with
        malware (slopsquatting), and pip runs a package's code during install.
   fix  Do not install `fastapi-jwt-easy-auth`. Find the real package that provides
        this feature and use it instead.

 HIGH  CORSMiddleware allows every origin with credentials  app/main.py:6
   why  Any website can call your API from a visitor's browser and act as that
        logged-in user.
   fix  Pass the exact frontend URLs (e.g. from an ALLOWED_ORIGINS env var) instead of "*".

╭───────────────────────────────────────────╮
│ ✗ Don't ship yet  score 0/100             │
│ Fix the critical and high findings first. │
│ 4 critical · 3 high · 1 medium · 1 low    │
╰───────────────────────────────────────────╯
```

No account, no config, nothing leaves your machine except package-name lookups on PyPI
(`--offline` turns those off).

## Check your project

```bash
okepy check                      # scan the current folder
okepy check --since main         # only problems in lines changed since main (great for PRs and agent sessions)
okepy check --fix-prompt         # print a ready-made prompt for your agent
okepy check --fix-prompt | claude -p   # or pipe it straight in
okepy check --json               # machine-readable report
okepy check --fail-on medium     # exit code 1 at this severity or worse (default: high)
okepy check --only secrets       # run a single pack
```

What it checks:

| Pack | Finds |
|---|---|
| **secrets** | OpenAI, Anthropic, AWS, GitHub, Stripe, Slack, Supabase keys, private keys, database URLs with passwords, hardcoded `SECRET_KEY`s |
| **agent-files** | committed `.env` files, committed `.claude/settings.local.json`, literal tokens in `.mcp.json` and other agent configs, committed agent chat logs |
| **dependencies** | packages that don't exist on PyPI (hallucinated), packages less than 30 days old, typosquats like `reqeusts`, unpinned deps with no lockfile |
| **production-config** | Django `DEBUG`/`SECRET_KEY`/`ALLOWED_HOSTS`, DRF default `AllowAny`, insecure cookies, open CORS in Django/FastAPI/Flask, Flask debug mode and secret keys |
| **routes** | endpoints that change data without a login, admin endpoints without a login or role check, and (with `--since`) endpoints that **lost** their login |

Every rule, and how to silence one with `# okepy: ignore[rule]` or `[tool.okepy]`, is listed in
[docs/CHECKS.md](docs/CHECKS.md).

## See every endpoint and who can call it

```bash
okepy routes                     # every route, and whether it needs a login
okepy routes --public            # only the ones anyone can call
okepy routes --since main        # new routes, and routes that lost their login or role check
okepy routes --json
```

```text
 Method   Path                        Auth     Protected by                            Handler
 POST     /api/v1/items/              login    Depends(CurrentUser)                    create_item
 DELETE   /api/v1/users/{user_id}     role     Depends(get_current_active_superuser)   delete_user
 POST     /api/v1/users/signup        public                                           register_user
 GET      /api/v1/utils/health-check/ public                                           health_check
23 routes · 17 need login · 6 public   (excerpt from the official FastAPI full-stack template)
```

okepy reads the code instead of running it. It follows routers and prefixes across files, and understands:

- **FastAPI:** `Depends`/`Security` (including `Annotated` aliases like `CurrentUser`, OAuth2/API-key schemes, and dependencies of dependencies), router and `include_router` dependencies, and `required=False` optional logins
- **Flask:** blueprints and their prefixes, `@login_required`/`@jwt_required` and other auth decorators, `before_request` guards, Flask-RESTful resources
- **Django and DRF:** the URLconf `include()` tree, routers and viewsets (including `@action`), `permission_classes` (including inherited ones and `...OrReadOnly`), the DRF `DEFAULT_PERMISSION_CLASSES`, `LoginRequiredMixin`, `@login_required`, `LoginRequiredMiddleware`, and the admin

It's static analysis, so treat "public" as "okepy found no login check". Custom middleware that
checks auth for every request isn't detected yet.

### In CI

```yaml
- uses: actions/checkout@v4
  with:
    fetch-depth: 0   # --since needs history to find the merge base
- run: pipx run okepy check --since origin/${{ github.base_ref }}
```

`--since` also compares the route map with the base branch, so a PR that removes a login check fails
even when the route's own lines didn't change. Agent hooks, an MCP server and a GitHub Action with PR
comments are next. See [docs/PIVOT.md](docs/PIVOT.md).

## Install

```bash
pip install okepy
```

No install needed:
```bash
uvx okepy create
pipx run okepy create
```

### One-line install from GitHub (latest release)

macOS / Linux:
```bash
curl -fsSL https://raw.githubusercontent.com/Okapi-Labs/okepy/main/scripts/install.sh | bash
```

Windows (PowerShell):
```powershell
irm https://raw.githubusercontent.com/Okapi-Labs/okepy/main/scripts/install.ps1 | iex
```

## 2. Core Commands

### `okepy create` — Scaffold a new project

Run the interactive wizard:
```bash
okepy create
```

Or non-interactive:
```bash
okepy create --name myapi --framework django --type api --defaults
```

### `okepy init` — Adopt okepy in an existing project

Inspect an existing repository and generate a structured project profile with maturity score and recommendations:

```bash
cd my-existing-project
okepy init
```

Output machine-readable JSON:
```bash
okepy init --json
```

### `okepy context` — Generate AI agent context

## Scaffold a new project

okepy also generates secure-by-default Django, FastAPI and Flask projects.

```bash
okepy context
okepy context --agent claude
okepy context --agent cursor
okepy context --agent all
```

### `okepy skill` — Manage and install agent skills

List, inspect, and install official AI Agent Skills (`okepy skill list`, `okepy skill show`, `okepy skill path`, `okepy skill install`):

```bash
okepy skill list
okepy skill show okepy
okepy skill path okepy
okepy skill install --agent claude
okepy skill install --agent cursor --dry-run
```


### Run it

Diagnose project health and automatically remediate low-risk issues safely:

```bash
okepy doctor
okepy doctor --fix
okepy doctor --fix --dry-run
```

### `okepy add <feature>` — Add modular capabilities

Add features like `auth`, `jwt`, `postgres`, `redis`, `celery`, `docker`, `github_actions` idempotently:

```bash
okepy add redis
okepy add celery
okepy add docker --dry-run
```

### `okepy remove <feature>` — Remove capabilities safely

Safely remove modular features with dependency checks and file safety guarantees:

```bash
okepy remove redis
okepy remove docker --dry-run
```

### `okepy diff` & `okepy apply` — Declarative project configuration (`okepy.yaml`)

Define desired project state in `okepy.yaml`:

```yaml
project:
  name: my-api
  framework: fastapi

database:
  engine: postgres

auth:
  provider: jwt

infrastructure:
  redis: true
  celery: true
  docker: true
```

Compare desired vs actual state:
```bash
okepy diff
okepy diff --json
```

Reconcile state:
```bash
okepy apply
okepy apply --dry-run
```

---

## Scaffold features

| Category | Features |
|----------|----------|
| Auth | Email/password, JWT, refresh tokens, Google OAuth, GitHub OAuth, magic link, OTP |
| Database | PostgreSQL, MySQL, SQLite |
| Infrastructure | Redis, Celery, Docker, Docker Compose |
| Storage | AWS S3, Cloudinary |
| Docs | Swagger, ReDoc |
| Quality | Pytest, logging, GitHub Actions |

## AI Agent Skill

`okepy` includes an official [Agent Skill](skills/okepy/SKILL.md) that teaches AI coding agents (Antigravity/AGY, Claude Code, Cursor, Codex) to use `okepy` as their Python backend infrastructure tool.

See [docs/agent-skill-setup.md](docs/agent-skill-setup.md) for installation and configuration instructions.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT

