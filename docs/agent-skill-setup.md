# okepy Agent Skill Setup & Installation Guide

This guide explains how to install and register the portable `okepy` Agent Skill across different AI coding agent environments.

---

## 1. Antigravity / Gemini CLI (`agy`)

### Repository-Level Installation (Recommended for okepy projects)
Copy or link the `skills/okepy` directory into your project's `.agents/skills/` directory:

```bash
mkdir -p .agents/skills
cp -r path/to/okapy/skills/okepy .agents/skills/
```

### Global Installation
To make `okepy` available across all projects on your machine, copy the skill to the global config folder:

```bash
mkdir -p ~/.gemini/config/skills
cp -r path/to/okapy/skills/okepy ~/.gemini/config/skills/
```

---

## 2. Cursor / Claude Code / Codex Environment Integration

`okepy` can automatically export agent guidelines and context for Cursor, Claude Code, Codex, and standard `AGENTS.md` format using the `okepy context` command:

```bash
# Export AGENTS.md context for AI agents
okepy context --agent agents --target ./my_project

# Export Claude Code context
okepy context --agent claude --target ./my_project

# Export Cursor rules (.cursorrules)
okepy context --agent cursor --target ./my_project

# Export all supported agent contexts
okepy context --agent all --target ./my_project
```

---

## 3. Verifying Installation

Ask your AI coding agent:
> *"How do I scaffold a FastAPI project with Postgres and Celery using okepy?"*

If the skill is loaded, the agent will recommend deterministic `okepy create` and `okepy add` commands rather than writing raw boilerplate code.
