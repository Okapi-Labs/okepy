# Feature Management (`okepy add` & `okepy remove`)

`okepy add` injects production-ready feature modules into existing or newly created projects.

## Common Feature Modules

- `postgresql` / `mysql` / `sqlite`: Database connectors & ORM settings.
- `redis`: Caching & session store.
- `celery`: Asynchronous task execution & worker setup.
- `jwt`: Authentication & security middleware.
- `docker`: Multi-stage Dockerfile & docker-compose configuration.
- `github_actions`: CI/CD workflow definitions.

## Imperative Usage

```bash
# Add Celery background workers
okepy add celery --target ./my_project

# Add Redis support
okepy add redis --target ./my_project

# Add JWT authentication
okepy add jwt --target ./my_project

# Preview feature addition without writing files
okepy add postgresql --dry-run --target ./my_project
```

## Imperative Feature Removal

```bash
# Remove unused feature
okepy remove redis --target ./my_project
```
