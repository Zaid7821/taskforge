import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.models.enums import (
    IssueKind,
    ProjectHealth,
    ProjectRole,
    ProjectStatus,
    ProjectTemplate,
    ProjectVisibility,
    SprintState,
    StatusCategory,
)
from app.schemas.common import ORM, UserBrief

HEX = r"^#[0-9a-fA-F]{6}$"


# ------------------------------------------------------------------ configuration


class StatusOut(ORM):
    id: uuid.UUID
    name: str
    category: StatusCategory
    color: str
    position: int
    wip_limit: int | None


class TypeOut(ORM):
    id: uuid.UUID
    name: str
    kind: IssueKind
    color: str
    position: int


class PriorityOut(ORM):
    id: uuid.UUID
    name: str
    level: int
    color: str


class LabelOut(ORM):
    id: uuid.UUID
    name: str
    color: str


class LabelCreate(BaseModel):
    name: str = Field(min_length=1, max_length=48)
    color: str = Field(default="#64748b", pattern=HEX)


class TransitionOut(ORM):
    id: uuid.UUID
    name: str
    from_status_id: uuid.UUID | None
    to_status_id: uuid.UUID
    allowed_roles: list[str]
    require_assignee: bool
    require_estimate: bool
    require_subtasks_done: bool


class WorkflowOut(ORM):
    id: uuid.UUID
    name: str
    enforce_transitions: bool


class SprintBrief(ORM):
    id: uuid.UUID
    name: str
    state: SprintState
    start_date: date | None
    end_date: date | None
    goal: str | None


# ------------------------------------------------------------------ projects


class ProgressOut(BaseModel):
    total: int
    done: int
    in_progress: int
    total_points: float
    done_points: float
    percent: float


class ProjectOut(ORM):
    id: uuid.UUID
    workspace_id: uuid.UUID
    key: str
    name: str
    description: str | None
    icon: str
    color: str
    template: ProjectTemplate
    visibility: ProjectVisibility
    status: ProjectStatus
    lead: UserBrief | None
    team_id: uuid.UUID | None
    start_date: date | None
    target_date: date | None
    health: ProjectHealth
    created_at: datetime
    role: ProjectRole
    progress: ProgressOut


class ProjectCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    key: str = Field(min_length=2, max_length=10)
    template: ProjectTemplate = ProjectTemplate.scrum
    description: str | None = Field(default=None, max_length=20000)
    lead_id: uuid.UUID | None = None
    team_id: uuid.UUID | None = None
    visibility: ProjectVisibility = ProjectVisibility.workspace
    start_date: date | None = None
    target_date: date | None = None
    icon: str = Field(default="rocket", max_length=32)
    color: str = Field(default="#6366f1", pattern=HEX)


class ProjectUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=20000)
    lead_id: uuid.UUID | None = None
    team_id: uuid.UUID | None = None
    visibility: ProjectVisibility | None = None
    start_date: date | None = None
    target_date: date | None = None
    icon: str | None = Field(default=None, max_length=32)
    color: str | None = Field(default=None, pattern=HEX)
    status: ProjectStatus | None = None


class ProjectMemberOut(BaseModel):
    user: UserBrief
    role: ProjectRole
    explicit: bool


class ProjectMemberIn(BaseModel):
    user_id: uuid.UUID
    role: ProjectRole = ProjectRole.member


class ProjectConfigOut(BaseModel):
    project: ProjectOut
    role: ProjectRole
    workflow: WorkflowOut
    statuses: list[StatusOut]
    transitions: list[TransitionOut]
    types: list[TypeOut]
    priorities: list[PriorityOut]
    labels: list[LabelOut]
    members: list[ProjectMemberOut]
    sprints: list[SprintBrief]


class ProjectUpdatePostIn(BaseModel):
    health: ProjectHealth
    body: str = Field(min_length=1, max_length=5000)


class ProjectUpdatePostOut(ORM):
    id: uuid.UUID
    health: ProjectHealth
    body: str
    author: UserBrief | None
    created_at: datetime


# ------------------------------------------------------------------ issues


class IssueRef(ORM):
    id: uuid.UUID
    key: str
    summary: str


class IssueSummary(ORM):
    id: uuid.UUID
    project_id: uuid.UUID
    key: str
    number: int
    summary: str
    type_id: uuid.UUID
    status_id: uuid.UUID
    priority_id: uuid.UUID
    assignee: UserBrief | None
    labels: list[LabelOut]
    story_points: Decimal | None
    due_date: date | None
    start_date: date | None
    rank: str
    parent_id: uuid.UUID | None
    sprint_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None
    created_by_ai: bool
    child_count: int = 0
    child_done_count: int = 0
    comment_count: int = 0


class AttachmentOut(ORM):
    id: uuid.UUID
    filename: str
    content_type: str
    size_bytes: int
    uploader: UserBrief | None
    created_at: datetime


class IssueDetail(IssueSummary):
    description: str | None
    reporter: UserBrief | None
    parent: IssueRef | None
    children: list[IssueSummary]
    watchers: list[UserBrief]
    watching: bool
    attachments: list[AttachmentOut]
    allowed_status_ids: list[uuid.UUID]
    project_key: str


class IssueCreate(BaseModel):
    summary: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=100_000)
    type_id: uuid.UUID | None = None
    status_id: uuid.UUID | None = None
    priority_id: uuid.UUID | None = None
    assignee_id: uuid.UUID | None = None
    label_ids: list[uuid.UUID] = Field(default_factory=list, max_length=20)
    parent_id: uuid.UUID | None = None
    sprint_id: uuid.UUID | None = None
    story_points: Decimal | None = Field(default=None, ge=0, le=999)
    start_date: date | None = None
    due_date: date | None = None

    @field_validator("summary")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Summary cannot be blank")
        return v


class IssueUpdate(BaseModel):
    """PATCH semantics: only fields present in the request body are changed; null clears."""

    summary: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=100_000)
    type_id: uuid.UUID | None = None
    status_id: uuid.UUID | None = None
    priority_id: uuid.UUID | None = None
    assignee_id: uuid.UUID | None = None
    label_ids: list[uuid.UUID] | None = Field(default=None, max_length=20)
    parent_id: uuid.UUID | None = None
    sprint_id: uuid.UUID | None = None
    story_points: Decimal | None = Field(default=None, ge=0, le=999)
    start_date: date | None = None
    due_date: date | None = None


class IssueMove(BaseModel):
    status_id: uuid.UUID | None = None
    prev_id: uuid.UUID | None = Field(default=None, description="Issue that should precede the moved one")
    next_id: uuid.UUID | None = Field(default=None, description="Issue that should follow the moved one")
    sprint_id: uuid.UUID | None = None
    set_sprint: bool = Field(default=False, description="Apply sprint_id (null = backlog)")


class IssueSearchIn(BaseModel):
    filter: dict[str, Any] | None = None
    sort: list[dict[str, Any]] | None = None
    limit: int = Field(default=50, ge=1, le=200)
    offset: int = Field(default=0, ge=0)


class BoardColumn(BaseModel):
    status: StatusOut
    issues: list[IssueSummary]


class BoardOut(BaseModel):
    columns: list[BoardColumn]
    sprint: SprintBrief | None
    truncated: bool


class ActivityOut(ORM):
    id: uuid.UUID
    actor: UserBrief | None
    action: str
    field: str | None
    old_value: str | None
    new_value: str | None
    via_ai: bool
    created_at: datetime


class BulkUpdateIn(BaseModel):
    issue_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)
    changes: IssueUpdate


class SearchResultOut(BaseModel):
    issues: list[IssueSummary]
    projects: list[dict]


class ViewKind(BaseModel):
    view: Literal["list", "board"] = "list"
