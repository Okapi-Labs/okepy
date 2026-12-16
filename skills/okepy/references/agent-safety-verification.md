# Agent Safety, Inspection, and Verification Guidelines

## 1. Safety & Non-Destructive Operation

- **Always Dry-Run First When Uncertain**: Use `--dry-run` with `create`, `add`, `apply`, or `doctor` when modifying complex projects.
- **Never Force Overwrite Uncommitted Work**: Respect project files; use `okepy diff` before `okepy apply`.
- **Prefer Deterministic Tools**: Avoid generating hand-written Dockerfiles, database engines, tasks, or settings modules from memory when `okepy` handles framework-specific conventions automatically.

## 2. Post-Operation Inspection Checklist

After running any `okepy` command:

1. **Inspect `pyproject.toml`**: Verify added dependencies.
2. **Inspect Configuration**: Check settings files (e.g. `core/config.py`, `settings.py`, `.env.example`).
3. **Inspect Feature Entrypoints**: Verify wired database adapters, auth router, or Celery workers.
4. **Run `okepy doctor`**: Confirm zero critical issues or warnings.
5. **Run Test Suite**: Run `pytest` or `python -m unittest` to confirm project integrity.

## 3. Context Generation (`okepy context`)

To ensure sub-agents or future interactions have complete project guidelines:

```bash
okepy context --agent agents --target ./my_project
```

This generates `AGENTS.md` tailored specifically to the project's detected framework and feature stack.
