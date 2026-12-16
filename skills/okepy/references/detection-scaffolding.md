# Detection and Scaffolding Workflow

## Project Detection

When presented with a user request involving a Python backend project:

1. Check for `okepy.yaml`, `pyproject.toml`, or `requirements.txt` in the root directory.
2. If `okepy.yaml` exists:
   - Run `okepy init --target <dir>` to verify state.
3. If no `okepy.yaml` exists but Python files exist:
   - Run `okepy init --target <dir>` to inspect project structure and scaffold an initial `okepy.yaml` profile.

## New Project Scaffolding

When starting from scratch:

- Command: `okepy create --name <name> --framework <framework> --db <database> --defaults -y`
- Supported Frameworks: `fastapi`, `django`, `flask`
- Supported Databases: `postgresql`, `mysql`, `sqlite`
- Flags:
  - `--defaults`: Use default architecture choices non-interactively.
  - `-y` / `--yes`: Skip confirmation prompts.
  - `--target <path>`: Output directory for project files.
  - `--dry-run`: Preview file creation without writing to disk.

### Example Scaffolding Command

```bash
okepy create --name analytics_api --framework fastapi --db postgresql --defaults -y --target ./analytics_api
```
