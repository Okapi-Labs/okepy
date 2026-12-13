# okepy pivot: the safety check for AI-written Python backends

> **Status:** proposal (2026-12). Replaces the "create-vite for Python" positioning.
> The scaffolder stays as a secondary feature. It is no longer the headline.

## One-line pitch

**`uvx okepy check`: see what your AI agent just changed in your Python backend's
security and production setup, before you ship.**

okepy reads Django, FastAPI and Flask code the way a senior reviewer does. It finds the
mistakes coding agents usually make, explains them in plain language, and produces a
fix list the agent can act on. It runs in three places: in the terminal, inside the
agent's loop (hooks and MCP), and on every pull request.

---

## 1. Why the old idea stalled

Scaffolding was a real pain in 2022. By 2026, any agent can generate a Django or FastAPI
project in about a minute, so `okepy create` saves almost no time. The bottleneck has
moved. **Writing code is now cheap; trusting it is expensive.**

## 2. What the research says people put up with

| Pain | Evidence | What people do today |
|---|---|---|
| **Secrets leak.** Agents hardcode keys, and they also leak them through agent settings files and chat logs. | AI-assisted commits contain hardcoded secrets about twice as often as human commits (3.2% vs 1.5%). Apiiro found 1,379 secrets in public Claude Code settings files. Backslash found that about 70% of secrets in agent logs got there through the agent's own actions. | Generic secret scanners that don't check `.claude/`, `.cursor/` or agent transcripts. |
| **Shipped apps are wide open.** Endpoints have no auth, `DEBUG=True`, `CORS *`, and there is no rate limiting. | Escape scanned about 5,600 vibe-coded apps and found 2,000+ vulnerabilities, 400+ exposed secrets and 175 cases of exposed PII. AI-attributed CVEs rose from 6 to 35 a month in early 2026 (Georgia Tech). | Hoping, or paying for an enterprise tool. |
| **Hallucinated packages (slopsquatting).** Agents `pip install` packages that don't exist, and attackers register those names. | Trend Micro, the CSA research note (May 2026) and Aikido's `react-codeshift` case. `pip` runs code at install time. | Nothing automatic. Registries have no defense. |
| **Fake verification.** Agents write tests that only check for HTTP 200, so the code "works" but doesn't fit the project. | Commonly reported on HN and dev.to. "The 80% problem." | Manual review, which defeats the point of using an agent. |
| **The developer can't see what changed.** After a 2-hour agent session, nobody knows which endpoints became public. | Context drift is reported as ~40% of agent failures (mabl). | Reading the whole diff. |

The deeper want is the same across devs, vibecoders and indie hackers: **"I want to keep
the speed of agents without the fear that I just shipped something embarrassing or
dangerous."** They don't want another dashboard. They want a confident **yes or no,
plus exactly what to fix.**

## 3. Why okepy and not something else

The "vibe-coding security scanner" space is already filling up: vibeaudit, vibe-audit,
Trishul, VibeDoctor, plus generic tools such as gitleaks and semgrep. Building another
general scanner would lose. okepy wins on three things those tools mostly don't do:

1. **It understands Python frameworks, not just patterns.** It builds a real **route map**
   (every endpoint, method, auth and permission class) from Django URLconfs and DRF
   viewsets, FastAPI `Depends` and Flask decorators. The existing `okepy init` inspector
   and years of framework templates already give this repo a head start.
2. **It reports diffs, not full audits.** `okepy check --since main` answers *"what did
   this session or PR change about my attack surface?"*, for example *"3 new public
   POST endpoints, 1 new dependency 4 days old with 12 downloads."* Nobody wants 400
   findings. Everyone wants to know what is new.
3. **It runs inside the agent loop, not after it.** It ships as a Claude Code / Cursor /
   Codex hook and an MCP server, so the agent gets blocked *before* `pip install
   hallucinated-pkg` and checks its own work before it says "done." The output is
   written for agents: a fix prompt, JSON and SARIF.

Python-first is also a deliberate niche. Most vibe-coding tooling targets JS, Supabase and
Lovable, while FastAPI is now the default backend that agents generate.

## 4. Product surface (what we build)

```
okepy check                  # full scan of the current project, gives a score and a verdict
okepy check --since main     # only what changed (the default in CI and hooks)
okepy check --fix-prompt     # writes a ready-to-paste prompt for your agent
okepy check --format sarif   # for GitHub code scanning
okepy routes                 # prints the route map with auth coverage
okepy deps verify <pkg>      # does it exist on PyPI? how old? typosquat risk?
okepy hook install           # wires the agent hooks (Claude Code, Cursor, Codex)
okepy mcp                    # MCP server: tools check, routes, deps_verify
okepy create                 # existing scaffolder, kept and repositioned as "secure by default"
```

### Check packs, in v1 priority order

1. **Secrets:** source, `.env` committed, `settings.py`, client bundles, **agent files**
   (`.claude/settings*.json`, `.cursor/`, `AGENTS.md`, transcripts in the repo).
2. **Dependency trust:** the package doesn't exist, is newer than 30 days, has very low
   downloads, is a near-name of a popular package, or isn't pinned. Checks against PyPI
   JSON, cached.
3. **Route auth coverage:** write endpoints (POST/PUT/PATCH/DELETE) with no auth, admin
   routes with no role check, `AllowAny` defaults, and IDOR hints (`get(id=...)` without
   an owner filter).
4. **Production config:** `DEBUG`, `SECRET_KEY` fallback, `ALLOWED_HOSTS=["*"]`, CORS `*`,
   no HTTPS or secure cookies, missing rate limiting on auth routes, unapplied or missing
   migrations.
5. **Test honesty:** endpoints with no test, and tests that only assert status codes.

Each finding contains: **what**, **why it matters (one sentence, no jargon)**, **where
(`file:line`)**, **a fix the agent can apply**.

## 5. Why this can earn stars

- **The first run gets a "wow" in 10 seconds.** `uvx okepy check` needs no config and no
  account. It prints a verdict and a route table people screenshot.
- **The output is shareable.** A README badge (`okepy: 92/100`), and a PR comment with a
  route-diff table that every collaborator sees, so every PR advertises the tool.
- **Agent-ecosystem distribution.** Listings in MCP registries, Claude Code plugin
  marketplaces, and "awesome-claude-code" / "awesome-mcp" lists. The hook install is a
  single command.
- **The timing fits the news.** Every new "vibe-coded app leaked X" story is a launch
  hook. We publish a "Python Vibe Report" from scanning public repos (anonymized).
- **Contributors can add checks easily.** Each check is one small Python class with a test
  fixture, using the same plugin system `features/` already has. "Good first issue"
  becomes "add a check."

## 6. Risks and answers

| Risk | Answer |
|---|---|
| Too many false positives, so people uninstall it. | Default to `--since` (diff-only), keep severities strict, add `# okepy: ignore[rule]`, and test every rule against fixtures from real repos. |
| Competitors add Python framework depth. | Move fast on route mapping and agent hooks, which are hard to do well and hard to copy. |
| Scope creep into a full SAST tool. | Only check things agents actually get wrong. Delegate to existing tools where they're better (we can wrap `bandit` / `pip-audit` results). |
| Agents themselves get better. | Agents improve at writing code, but checking it from outside is still needed. Linters, type checkers and CI all survived better programmers. |

## 7. Plan

**Phase A: core → release 0.3 "check"** *(done 2026-12-13)*
- [x] `checks/` framework: a `Check` ABC, a `Finding` model, a registry, and a severity model
- [x] Reuse `inspector/` for project profiling
- [x] Secrets pack (including agent files)
- [x] Dependency trust pack (PyPI lookup + cache + typosquat distance)
- [x] Production config pack (Django + FastAPI + Flask)
- [x] Terminal report, `--json`, `--fix-prompt`
- [x] `--since <ref>` diff mode (git)

**Phase B: route map → 0.4** *(done 2026-12-13)*
- [x] AST route extraction for FastAPI, Flask, Django URLconf/DRF routers
- [x] Auth coverage analysis + `okepy routes`
- [x] Route diff between two git refs
- [ ] Later: IDOR hints (lookups by id without an owner filter), auth done in custom middleware

**Phase C: in the loop (≈1 week) → 0.5**
- [ ] `okepy hook install` for Claude Code (PreToolUse on `pip/uv add` and a Stop-time check), Cursor, Codex
- [ ] `okepy mcp` server
- [ ] GitHub Action with a PR comment + SARIF upload

**Phase D: launch**
- [ ] New README: a GIF of an agent being stopped before it installs a hallucinated package
- [ ] Badge, docs site, a "Python Vibe Report" blog post
- [ ] Post on Show HN, r/Python, r/FastAPI, r/django, r/ClaudeAI, r/vibecoding, X, and MCP registries

## 8. Runner-up ideas (considered, ranked lower)

- **Context-file drift linter** (stale `AGENTS.md` / `CLAUDE.md`): this is a real pain, but
  agents-lint, ctxlint and Context-Evaluator already exist, and it isn't Python-specific.
  It could become a small check inside okepy.
- **Destructive-command guardrails for agents** (blocking `DROP`, `terraform destroy`,
  prod migrations): high value, but it isn't tied to okepy's Python expertise, and the
  agent vendors are building it into their products. okepy's hooks cover the
  Python-specific part (dangerous `manage.py` and migration commands).

## Sources

- CSA, AI-generated CVE surge: https://labs.cloudsecurityalliance.org/research/csa-research-note-ai-generated-code-vulnerability-surge-2026/
- Vibe coding security statistics 2026: https://www.stingrai.io/blog/vibe-coding-security-statistics-2026
- Vibe coding incidents 2025–2026: https://circlemount.com/insights/vibe-coding-security-incidents
- Trend Micro, slopsquatting: https://www.trendmicro.com/vinfo/tr/security/news/cybercrime-and-digital-threats/slopsquatting-when-ai-agents-hallucinate-malicious-packages
- CSA slopsquatting note: https://labs.cloudsecurityalliance.org/wp-content/uploads/2026/05/CSA_research_note_slopsquatting-ai-coding-assistant-supply-chain_20260503-csa-styled.pdf
- The 80% problem: https://www.augmentcode.com/guides/the-80-percent-problem-ai-agents-technical-debt
- A year of AI coding complaints: https://openchamber.dev/blog/ai-coding-complaints/
- Context engineering in OSS (arXiv): https://arxiv.org/html/2510.21413v4
- Competitors: https://pypi.org/project/vibeaudit/0.22.0/, https://github.com/ApacheWang/vibe-audit, https://github.com/Armur-Ai/Trishul, https://vibedoctor.io/
