# Overview & Agent Guidelines for okepy

`okepy` ("Okapi Python") is a Python backend infrastructure & scaffolding CLI tool designed for developers and AI coding agents. It automates repetitive setup, dependency management, configuration generation, and feature integration across backend frameworks (FastAPI, Django, Flask).

## Key Principles for AI Agents

1. **Deterministic Operations**: Always prefer CLI invocations like `okepy add redis` or `okepy create --name service --defaults` over writing boilerplate Python files by hand.
2. **Declarative State via `okepy.yaml`**: `okepy.yaml` is the source of truth for project features, framework type, and settings. Modifying `okepy.yaml` followed by `okepy diff` and `okepy apply` allows declarative configuration management.
3. **Safety First**: Before applying state changes on an existing project, run `okepy diff` or `okepy add <feature> --dry-run` to inspect planned changes.
4. **Verification**: Always run `okepy doctor` and the project's unit tests after scaffolding or modifying a project.
