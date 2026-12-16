from __future__ import annotations

from okepy.core.context import ProjectContext
from okepy.core.feature import Feature
from okepy.utils.templating import render_template


class RedisFeature(Feature):
    name = "redis"
    label = "Redis"
    description = "Redis caching and client integration."
    files_created = ["contrib/redis.py"]

    def install(self, context: ProjectContext) -> None:
        project_dir = context.project_dir
        ctx = {"package_name": context.package_name}

        contrib_dir = project_dir / "contrib"
        contrib_dir.mkdir(parents=True, exist_ok=True)

        init_file = contrib_dir / "__init__.py"
        if not init_file.exists():
            content = render_template("contrib/__init__.py.jinja", ctx)
            init_file.write_text(content, encoding="utf-8")

        content = render_template("contrib/redis.py.jinja", ctx)
        (contrib_dir / "redis.py").write_text(content, encoding="utf-8")

    def base_dependencies(self, context: ProjectContext | None = None) -> list[str]:
        return ["redis>=5.0"]

    def required_env(self) -> list[str]:
        return ["REDIS_URL"]
