from __future__ import annotations

from okepy.core.context import ProjectContext
from okepy.core.feature import Feature
from okepy.utils.templating import render_template


class DockerFeature(Feature):
    name = "docker"
    label = "Docker"
    description = "Containerize application with Docker and entrypoint script."
    files_created = ["Dockerfile", ".dockerignore", "docker-entrypoint.sh"]
    compatible_frameworks = ["django", "fastapi", "flask"]

    def install(self, context: ProjectContext) -> None:
        project_dir = context.project_dir
        ctx = {"package_name": context.package_name}

        content = render_template("Dockerfile.jinja", ctx)
        (project_dir / "Dockerfile").write_text(content, encoding="utf-8")

        content = render_template(".dockerignore.jinja", ctx)
        (project_dir / ".dockerignore").write_text(content, encoding="utf-8")

        content = render_template("docker-entrypoint.sh.jinja", ctx)
        entrypoint = project_dir / "docker-entrypoint.sh"
        entrypoint.write_text(content, encoding="utf-8")
        entrypoint.chmod(0o755)
