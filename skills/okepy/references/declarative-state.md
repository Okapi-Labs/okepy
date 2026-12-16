# Declarative State Reconciliation (`okepy diff` & `okepy apply`)

`okepy` enables GitOps-style declarative state management for Python backends via `okepy.yaml`.

## The Declarative Workflow

1. **Inspect / Edit `okepy.yaml`**: Edit desired features or configuration in `okepy.yaml`.
2. **Diff (`okepy diff`)**: Compare desired state against current filesystem state.
3. **Apply (`okepy apply`)**: Reconcile codebase state with `okepy.yaml`.

## `okepy diff`

```bash
# Compare desired state against actual filesystem state
okepy diff --target ./my_project

# Machine-readable output for programmatic decision making
okepy diff --target ./my_project --json
```

## `okepy apply`

```bash
# Preview reconciliation plan without making changes
okepy apply --target ./my_project --dry-run

# Reconcile project state non-interactively
okepy apply --target ./my_project --yes
```
