# Health Audit & Remediation (`okepy doctor`)

`okepy doctor` audits project health, checking for broken module wiring, missing dependencies, inconsistent `okepy.yaml` state, and security misconfigurations.

## Health Diagnostics

```bash
# Run health check on target directory
okepy doctor --target ./my_project
```

Output includes issue categories:
- Missing mandatory dependencies in `pyproject.toml`
- Unbound database connectors or environment variables
- Outdated or missing feature entrypoints

## Safe Remediation

```bash
# Dry-run remediation plan
okepy doctor --target ./my_project --fix --dry-run

# Execute remediation non-interactively
okepy doctor --target ./my_project --fix --yes
```

AI agents MUST run `okepy doctor` after performing any scaffolding or feature modification step.
