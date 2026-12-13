"""Data models for okepy checks: severities and findings."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class Severity(str, Enum):
    """How bad a finding is. Ordered from worst to least bad."""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"

    @property
    def rank(self) -> int:
        return _RANK[self]

    @property
    def penalty(self) -> int:
        """Points removed from the 100-point score for one finding of this severity."""
        return _PENALTY[self]


_RANK = {Severity.CRITICAL: 0, Severity.HIGH: 1, Severity.MEDIUM: 2, Severity.LOW: 3}
_PENALTY = {Severity.CRITICAL: 25, Severity.HIGH: 10, Severity.MEDIUM: 4, Severity.LOW: 1}


class Finding(BaseModel):
    """One problem found in the project."""

    rule: str = Field(description="Stable rule id, e.g. 'secrets/aws-key'.")
    title: str = Field(description="Short, plain-language summary of the problem.")
    severity: Severity
    why: str = Field(description="One sentence on why it matters.")
    fix: str = Field(description="What to do about it, written so an agent can act on it.")
    file: str | None = Field(default=None, description="Path relative to the project root.")
    line: int | None = Field(default=None, ge=1)
    from_diff: bool = Field(
        default=False,
        description="Found by comparing with the --since ref, so it's shown even if its own lines didn't change.",
    )

    @property
    def location(self) -> str:
        if self.file and self.line:
            return f"{self.file}:{self.line}"
        return self.file or "project"
