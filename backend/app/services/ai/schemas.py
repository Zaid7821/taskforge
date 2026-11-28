"""Strict schemas for AI output. Anything the model returns is validated before it is stored or shown."""

from typing import Literal

from pydantic import BaseModel, Field, field_validator

PriorityName = Literal["urgent", "high", "medium", "low", "none"]
PRIORITY_LEVEL = {"urgent": 4, "high": 3, "medium": 2, "low": 1, "none": 0}
FIBONACCI = [0, 0.5, 1, 2, 3, 5, 8, 13, 21]


def _clean(v: str) -> str:
    return " ".join(v.split()).strip()


class DraftIssue(BaseModel):
    summary: str = Field(min_length=3, max_length=200)
    description: str = Field(default="", max_length=8000)
    kind: Literal["story", "task", "bug"] = "task"
    priority: PriorityName = "medium"
    story_points: float | None = Field(default=None, ge=0, le=21)
    acceptance_criteria: list[str] = Field(default_factory=list, max_length=12)

    _s = field_validator("summary")(lambda cls, v: _clean(v))

    @field_validator("story_points")
    @classmethod
    def _fib(cls, v: float | None) -> float | None:
        if v is None:
            return None
        return min(FIBONACCI, key=lambda f: abs(f - v))

    @field_validator("acceptance_criteria")
    @classmethod
    def _ac(cls, v: list[str]) -> list[str]:
        return [_clean(x)[:300] for x in v if _clean(x)]


class DraftEpic(BaseModel):
    summary: str = Field(min_length=3, max_length=200)
    description: str = Field(default="", max_length=8000)

    _s = field_validator("summary")(lambda cls, v: _clean(v))


class GeneratedPlan(BaseModel):
    """Payload for kind=generate_tasks. Items become children of the epic when one is proposed."""

    epic: DraftEpic | None = None
    items: list[DraftIssue] = Field(min_length=1, max_length=25)


class EpicBreakdown(BaseModel):
    items: list[DraftIssue] = Field(min_length=1, max_length=20)


class AcceptanceCriteria(BaseModel):
    criteria: list[str] = Field(min_length=1, max_length=15)

    @field_validator("criteria")
    @classmethod
    def _c(cls, v: list[str]) -> list[str]:
        out = [_clean(x)[:300] for x in v if _clean(x)]
        if not out:
            raise ValueError("at least one criterion is required")
        return out


PAYLOAD_SCHEMAS = {
    "generate_tasks": GeneratedPlan,
    "breakdown_epic": EpicBreakdown,
    "acceptance_criteria": AcceptanceCriteria,
}
