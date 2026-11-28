import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.models.enums import IssueKind, ProjectRole, SprintState, StatusCategory
from app.schemas.issues import IssueSummary

HEX = r"^#[0-9a-fA-F]{6}$"


class SprintOut(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    name: str
    goal: str | None
    state: SprintState
    start_date: date | None
    end_date: date | None
    started_at: datetime | None
    completed_at: datetime | None
    committed_points: Decimal | None
    completed_points: Decimal | None
    sequence: int
    issue_count: int = 0
    done_count: int = 0
    points: float = 0
    done_points: float = 0


class SprintCreate(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    goal: str | None = Field(default=None, max_length=2000)
    start_date: date | None = None
    end_date: date | None = None


class SprintUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    goal: str | None = Field(default=None, max_length=2000)
    start_date: date | None = None
    end_date: date | None = None


class SprintStart(BaseModel):
    start_date: date | None = None
    end_date: date | None = None
    goal: str | None = Field(default=None, max_length=2000)


class SprintComplete(BaseModel):
    move_to: Literal["backlog"] | uuid.UUID = "backlog"


class SprintCompleteOut(BaseModel):
    completed_issues: int
    carried_over: int
    completed_points: float


class BacklogSprint(BaseModel):
    sprint: SprintOut
    issues: list[IssueSummary]


class BacklogOut(BaseModel):
    sprints: list[BacklogSprint]
    backlog: list[IssueSummary]
    epics: list[IssueSummary]


class SprintReportOut(BaseModel):
    sprint: SprintOut
    completed: list[IssueSummary]
    not_completed: list[IssueSummary]
    added_after_start: list[IssueSummary]
    removed: list[IssueSummary]


class StatusCreate(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    category: StatusCategory
    color: str = Field(default="#94a3b8", pattern=HEX)
    wip_limit: int | None = Field(default=None, ge=1, le=999)


class StatusUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=64)
    category: StatusCategory | None = None
    color: str | None = Field(default=None, pattern=HEX)
    wip_limit: int | None = Field(default=None, ge=1, le=999)


class StatusOrder(BaseModel):
    status_ids: list[uuid.UUID]


class TransitionCreate(BaseModel):
    name: str | None = Field(default=None, max_length=64)
    from_status_id: uuid.UUID | None = None
    to_status_id: uuid.UUID
    allowed_roles: list[ProjectRole] = Field(default_factory=lambda: [ProjectRole.admin, ProjectRole.member])
    require_assignee: bool = False
    require_estimate: bool = False
    require_subtasks_done: bool = False


class TransitionUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=64)
    allowed_roles: list[ProjectRole] | None = None
    require_assignee: bool | None = None
    require_estimate: bool | None = None
    require_subtasks_done: bool | None = None


class EnforcementIn(BaseModel):
    enforce_transitions: bool


class TypeCreate(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    kind: IssueKind
    color: str = Field(default="#3b82f6", pattern=HEX)


class TypeUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=64)
    color: str | None = Field(default=None, pattern=HEX)
