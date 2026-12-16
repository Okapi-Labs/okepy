from __future__ import annotations

from okepy.core.context import ProjectContext
from okepy.core.feature import Feature
from okepy.utils.templating import render_template


class CeleryFeature(Feature):
    name = "celery"
    label = "Celery"
    description = "Asynchronous task queue with Celery."
    dependencies = frozenset({"redis"})
    files_created = ["config/celery.py", "tasks.py"]

    def install(self, context: ProjectContext) -> None:
        project_dir = context.project_dir
        ctx = {"package_name": context.package_name}

        (project_dir / "config").mkdir(parents=True, exist_ok=True)
        content = render_template("celery.py.jinja", ctx)
        (project_dir / "config" / "celery.py").write_text(content, encoding="utf-8")

        content = render_template("tasks.py.jinja", ctx)
        (project_dir / "tasks.py").write_text(content, encoding="utf-8")

    def base_dependencies(self, context: ProjectContext | None = None) -> list[str]:
        return ["celery>=5.4"]

    def required_env(self) -> list[str]:
        return ["CELERY_BROKER_URL"]
