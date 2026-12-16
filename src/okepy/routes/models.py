"""The Route model."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Auth = Literal["required", "public", "unknown"]
WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


class Route(BaseModel):
    """One endpoint, as far as static analysis can tell."""

    methods: list[str] = Field(
        description='HTTP methods, or ["ANY"] when the view accepts every method.'
    )
    path: str
    handler: str = Field(description="Function or class that handles the request.")
    file: str
    line: int | None = None
    framework: str
    auth: Auth = "unknown"
    auth_via: str | None = Field(
        default=None, description="What protects it, e.g. Depends(get_current_user)."
    )
    role_check: bool = Field(
        default=False, description="Protected by an admin/staff/role/permission check."
    )
    csrf_exempt: bool = False

    @property
    def key(self) -> tuple[str, str]:
        """Identity used for diffs: (methods, path)."""
        return (",".join(self.methods), self.path)

    @property
    def writes(self) -> bool:
        return bool(WRITE_METHODS & set(self.methods))
