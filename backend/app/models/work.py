"""Projects, configuration (workflows, types, priorities, labels), issues and planning."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    ARRAY,
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TenantScoped, Timestamps, UUIDPk, str_enum, utcnow
from app.models.enums import (
    GoalStatus,
    IssueKind,
    ProjectHealth,
    ProjectRole,
    ProjectStatus,
    ProjectTemplate,
    ProjectVisibility,
    SprintState,
    StatusCategory,
)
from app.models.identity import User

# --------------------------------------------------------------------------- workflows


class Workflow(UUIDPk, TenantScoped, Timestamps, Base):
    __tablename__ = "workflows"

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    # False: any status may move to any status. True: only defined transitions are legal.
    enforce_transitions: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    statuses: Mapped[list["IssueStatus"]] = relationship(
        back_populates="workflow", order_by="IssueStatus.position", cascade="all, delete-orphan"
    )
    transitions: Mapped[list["WorkflowTransition"]] = relationship(
        back_populates="workflow", cascade="all, delete-orphan"
    )

    __table_args__ = (UniqueConstraint("id", "organization_id", name="uq_workflows_id_org"),)


class IssueStatus(UUIDPk, TenantScoped, Timestamps, Base):
    __tablename__ = "issue_statuses"

    workflow_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    category: Mapped[StatusCategory] = mapped_column(str_enum(StatusCategory), nullable=False)
    color: Mapped[str] = mapped_column(String(16), nullable=False, default="#94a3b8")
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    wip_limit: Mapped[int | None] = mapped_column(Integer)

    workflow: Mapped[Workflow] = relationship(back_populates="statuses")

    __table_args__ = (
        UniqueConstraint("workflow_id", "name"),
        CheckConstraint("wip_limit IS NULL OR wip_limit > 0", name="wip_positive"),
        ForeignKeyConstraint(
            ["workflow_id", "organization_id"],
            ["workflows.id", "workflows.organization_id"],
            ondelete="CASCADE",
        ),
    )


class WorkflowTransition(UUIDPk, TenantScoped, Timestamps, Base):
    __tablename__ = "workflow_transitions"

    workflow_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    # NULL means "from any status".
    from_status_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("issue_statuses.id", ondelete="CASCADE"))
    to_status_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("issue_statuses.id", ondelete="CASCADE"), nullable=False
    )
    allowed_roles: Mapped[list[str]] = mapped_column(
        ARRAY(String(16)), nullable=False, default=lambda: [ProjectRole.admin.value, ProjectRole.member.value]
    )
    require_assignee: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    require_estimate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    require_subtasks_done: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    workflow: Mapped[Workflow] = relationship(back_populates="transitions")

    __table_args__ = (
        UniqueConstraint("workflow_id", "from_status_id", "to_status_id", name="uq_transition_edge"),
        ForeignKeyConstraint(
            ["workflow_id", "organization_id"],
            ["workflows.id", "workflows.organization_id"],
            ondelete="CASCADE",
        ),
    )


# --------------------------------------------------------------------------- projects


class Project(UUIDPk, TenantScoped, Timestamps, Base):
    __tablename__ = "projects"

    workspace_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)
    key: Mapped[str] = mapped_column(String(10), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    icon: Mapped[str] = mapped_column(String(32), nullable=False, default="rocket")
    color: Mapped[str] = mapped_column(String(16), nullable=False, default="#6366f1")
    template: Mapped[ProjectTemplate] = mapped_column(str_enum(ProjectTemplate), nullable=False)
    visibility: Mapped[ProjectVisibility] = mapped_column(
        str_enum(ProjectVisibility), nullable=False, default=ProjectVisibility.workspace
    )
    status: Mapped[ProjectStatus] = mapped_column(str_enum(ProjectStatus), nullable=False, default=ProjectStatus.active)
    lead_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    team_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("teams.id", ondelete="SET NULL"))
    workflow_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    start_date: Mapped[date | None] = mapped_column(Date)
    target_date: Mapped[date | None] = mapped_column(Date)
    health: Mapped[ProjectHealth] = mapped_column(
        str_enum(ProjectHealth), nullable=False, default=ProjectHealth.on_track
    )
    issue_counter: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))

    lead: Mapped[User | None] = relationship(foreign_keys=[lead_id], lazy="joined")
    workflow: Mapped[Workflow] = relationship(foreign_keys=[workflow_id])

    __table_args__ = (
        UniqueConstraint("organization_id", "key"),
        UniqueConstraint("id", "organization_id", name="uq_projects_id_org"),
        CheckConstraint("key ~ '^[A-Z][A-Z0-9]{1,9}$'", name="key_format"),
        CheckConstraint("target_date IS NULL OR start_date IS NULL OR target_date >= start_date", name="dates"),
        ForeignKeyConstraint(
            ["workspace_id", "organization_id"],
            ["workspaces.id", "workspaces.organization_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["workflow_id", "organization_id"],
            ["workflows.id", "workflows.organization_id"],
            ondelete="RESTRICT",
        ),
    )


class ProjectMember(UUIDPk, TenantScoped, Timestamps, Base):
    __tablename__ = "project_members"

    project_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[ProjectRole] = mapped_column(str_enum(ProjectRole), nullable=False, default=ProjectRole.member)

    user: Mapped[User] = relationship(lazy="joined")

    __table_args__ = (
        UniqueConstraint("project_id", "user_id"),
        ForeignKeyConstraint(
            ["project_id", "organization_id"], ["projects.id", "projects.organization_id"], ondelete="CASCADE"
        ),
    )


class ProjectUpdate(UUIDPk, TenantScoped, Base):
    """Health/status update posted by a project lead."""

    __tablename__ = "project_updates"

    project_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)
    author_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    health: Mapped[ProjectHealth] = mapped_column(str_enum(ProjectHealth), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), default=utcnow)

    author: Mapped[User | None] = relationship(lazy="joined")

    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "organization_id"], ["projects.id", "projects.organization_id"], ondelete="CASCADE"
        ),
    )


class Goal(UUIDPk, TenantScoped, Timestamps, Base):
    __tablename__ = "goals"

    workspace_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    status: Mapped[GoalStatus] = mapped_column(str_enum(GoalStatus), nullable=False, default=GoalStatus.planned)
    target_date: Mapped[date | None] = mapped_column(Date)

    owner: Mapped[User | None] = relationship(lazy="joined")

    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "organization_id"],
            ["workspaces.id", "workspaces.organization_id"],
            ondelete="CASCADE",
        ),
    )


class GoalProject(UUIDPk, TenantScoped, Base):
    __tablename__ = "goal_projects"

    goal_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("goals.id", ondelete="CASCADE"), nullable=False)
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )

    __table_args__ = (UniqueConstraint("goal_id", "project_id"),)


# --------------------------------------------------------------------------- configuration


class IssueType(UUIDPk, TenantScoped, Timestamps, Base):
    __tablename__ = "issue_types"

    project_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    kind: Mapped[IssueKind] = mapped_column(str_enum(IssueKind), nullable=False)
    color: Mapped[str] = mapped_column(String(16), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    __table_args__ = (
        UniqueConstraint("project_id", "name"),
        ForeignKeyConstraint(
            ["project_id", "organization_id"], ["projects.id", "projects.organization_id"], ondelete="CASCADE"
        ),
    )


class IssuePriority(UUIDPk, TenantScoped, Base):
    """Organization-wide priority scale. Higher ``level`` is more urgent."""

    __tablename__ = "issue_priorities"

    name: Mapped[str] = mapped_column(String(32), nullable=False)
    level: Mapped[int] = mapped_column(Integer, nullable=False)
    color: Mapped[str] = mapped_column(String(16), nullable=False)

    __table_args__ = (UniqueConstraint("organization_id", "level"), UniqueConstraint("organization_id", "name"))


class IssueLabel(UUIDPk, TenantScoped, Timestamps, Base):
    __tablename__ = "issue_labels"

    workspace_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(48), nullable=False)
    color: Mapped[str] = mapped_column(String(16), nullable=False, default="#64748b")

    __table_args__ = (
        UniqueConstraint("workspace_id", "name"),
        ForeignKeyConstraint(
            ["workspace_id", "organization_id"],
            ["workspaces.id", "workspaces.organization_id"],
            ondelete="CASCADE",
        ),
    )


# --------------------------------------------------------------------------- planning


class Sprint(UUIDPk, TenantScoped, Timestamps, Base):
    __tablename__ = "sprints"

    project_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    goal: Mapped[str | None] = mapped_column(Text)
    state: Mapped[SprintState] = mapped_column(str_enum(SprintState), nullable=False, default=SprintState.planned)
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    committed_points: Mapped[Decimal | None] = mapped_column(Numeric(8, 1))
    completed_points: Mapped[Decimal | None] = mapped_column(Numeric(8, 1))
    sequence: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __table_args__ = (
        UniqueConstraint("id", "organization_id", name="uq_sprints_id_org"),
        CheckConstraint("end_date IS NULL OR start_date IS NULL OR end_date >= start_date", name="dates"),
        # At most one active sprint per project, enforced by the database.
        Index("uq_sprints_one_active", "project_id", unique=True, postgresql_where="state = 'active'"),
        ForeignKeyConstraint(
            ["project_id", "organization_id"], ["projects.id", "projects.organization_id"], ondelete="CASCADE"
        ),
    )


# --------------------------------------------------------------------------- issues


class Issue(UUIDPk, TenantScoped, Timestamps, Base):
    __tablename__ = "issues"

    project_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    key: Mapped[str] = mapped_column(String(24), nullable=False)
    type_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("issue_types.id"), nullable=False)
    status_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("issue_statuses.id"), nullable=False)
    priority_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("issue_priorities.id"), nullable=False)
    summary: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    assignee_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    reporter_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    parent_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("issues.id", ondelete="SET NULL"))
    sprint_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("sprints.id", ondelete="SET NULL"))
    story_points: Mapped[Decimal | None] = mapped_column(Numeric(5, 1))
    start_date: Mapped[date | None] = mapped_column(Date)
    due_date: Mapped[date | None] = mapped_column(Date)
    rank: Mapped[str] = mapped_column(String(64, collation="C"), nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by_ai: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    search_vector: Mapped[str] = mapped_column(
        TSVECTOR,
        Computed(
            "setweight(to_tsvector('english'::regconfig, coalesce(summary, '')), 'A') || "
            "setweight(to_tsvector('english'::regconfig, coalesce(description, '')), 'B')",
            persisted=True,
        ),
        deferred=True,
    )

    type: Mapped[IssueType] = relationship(lazy="joined")
    status: Mapped[IssueStatus] = relationship(lazy="joined")
    priority: Mapped[IssuePriority] = relationship(lazy="joined")
    assignee: Mapped[User | None] = relationship(foreign_keys=[assignee_id], lazy="joined")
    reporter: Mapped[User | None] = relationship(foreign_keys=[reporter_id], lazy="joined")
    labels: Mapped[list[IssueLabel]] = relationship(secondary="issue_label_links", lazy="selectin")

    __table_args__ = (
        UniqueConstraint("project_id", "number"),
        UniqueConstraint("organization_id", "key"),
        UniqueConstraint("id", "organization_id", name="uq_issues_id_org"),
        CheckConstraint("story_points IS NULL OR story_points >= 0", name="points_nonneg"),
        CheckConstraint("parent_id IS NULL OR parent_id <> id", name="not_own_parent"),
        Index("ix_issues_project_status_rank", "project_id", "status_id", "rank"),
        Index("ix_issues_project_sprint", "project_id", "sprint_id"),
        Index("ix_issues_assignee", "assignee_id"),
        Index("ix_issues_parent", "parent_id"),
        Index("ix_issues_due", "project_id", "due_date"),
        Index("ix_issues_search", "search_vector", postgresql_using="gin"),
        ForeignKeyConstraint(
            ["project_id", "organization_id"], ["projects.id", "projects.organization_id"], ondelete="CASCADE"
        ),
    )


class IssueLabelLink(Base):
    __tablename__ = "issue_label_links"

    issue_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("issues.id", ondelete="CASCADE"), primary_key=True)
    label_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("issue_labels.id", ondelete="CASCADE"), primary_key=True, index=True
    )


class SprintIssue(UUIDPk, TenantScoped, Base):
    """History of sprint membership (scope change & carry-over reporting)."""

    __tablename__ = "sprint_issues"

    sprint_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)
    issue_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("issues.id", ondelete="CASCADE"), nullable=False, index=True
    )
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    added_after_start: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Set when the sprint completes: "completed" or "carried_over".
    outcome: Mapped[str | None] = mapped_column(String(16))
    points_at_completion: Mapped[Decimal | None] = mapped_column(Numeric(5, 1))

    __table_args__ = (
        Index("uq_sprint_issues_open", "sprint_id", "issue_id", unique=True, postgresql_where="removed_at IS NULL"),
        ForeignKeyConstraint(
            ["sprint_id", "organization_id"], ["sprints.id", "sprints.organization_id"], ondelete="CASCADE"
        ),
    )


class IssueComment(UUIDPk, TenantScoped, Timestamps, Base):
    __tablename__ = "issue_comments"

    issue_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)
    author_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    body: Mapped[str] = mapped_column(Text, nullable=False)
    edited: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    author: Mapped[User | None] = relationship(lazy="joined")

    __table_args__ = (
        ForeignKeyConstraint(
            ["issue_id", "organization_id"], ["issues.id", "issues.organization_id"], ondelete="CASCADE"
        ),
    )


class IssueAttachment(UUIDPk, TenantScoped, Base):
    __tablename__ = "issue_attachments"

    issue_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)
    uploader_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(127), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), default=utcnow)

    uploader: Mapped[User | None] = relationship(lazy="joined")

    __table_args__ = (
        ForeignKeyConstraint(
            ["issue_id", "organization_id"], ["issues.id", "issues.organization_id"], ondelete="CASCADE"
        ),
    )


class IssueWatcher(UUIDPk, TenantScoped, Base):
    __tablename__ = "issue_watchers"

    issue_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )

    __table_args__ = (
        UniqueConstraint("issue_id", "user_id"),
        ForeignKeyConstraint(
            ["issue_id", "organization_id"], ["issues.id", "issues.organization_id"], ondelete="CASCADE"
        ),
    )


class IssueActivity(UUIDPk, TenantScoped, Base):
    """Append-only change log. Analytics replay status changes from here."""

    __tablename__ = "issue_activity"

    issue_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    project_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(32), nullable=False)  # created | updated | commented | ...
    field: Mapped[str | None] = mapped_column(String(32))
    old_value: Mapped[str | None] = mapped_column(Text)
    new_value: Mapped[str | None] = mapped_column(Text)
    meta: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    via_ai: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), default=utcnow, nullable=False
    )

    actor: Mapped[User | None] = relationship(lazy="joined")

    __table_args__ = (
        Index("ix_issue_activity_issue_created", "issue_id", "created_at"),
        ForeignKeyConstraint(
            ["issue_id", "organization_id"], ["issues.id", "issues.organization_id"], ondelete="CASCADE"
        ),
    )


# --------------------------------------------------------------------------- collaboration & governance


class Notification(UUIDPk, TenantScoped, Base):
    __tablename__ = "notifications"

    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    kind: Mapped[str] = mapped_column(String(32), nullable=False)  # assigned | mentioned | commented | ...
    issue_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("issues.id", ondelete="CASCADE"))
    project_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("projects.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    body: Mapped[str | None] = mapped_column(Text)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), default=utcnow)

    actor: Mapped[User | None] = relationship(foreign_keys=[actor_id], lazy="joined")

    __table_args__ = (Index("ix_notifications_user_unread", "user_id", "read_at", "created_at"),)


class SavedFilter(UUIDPk, TenantScoped, Timestamps, Base):
    __tablename__ = "saved_filters"

    workspace_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)
    project_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("projects.id", ondelete="CASCADE"))
    owner_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    query: Mapped[dict] = mapped_column(JSONB, nullable=False)
    sort: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    view: Mapped[str] = mapped_column(String(16), nullable=False, default="list")  # list | board
    is_shared: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "organization_id"],
            ["workspaces.id", "workspaces.organization_id"],
            ondelete="CASCADE",
        ),
    )


class AuditLog(UUIDPk, Base):
    __tablename__ = "audit_logs"

    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    actor_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(32), nullable=False)
    entity_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    data: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    ip_address: Mapped[str | None] = mapped_column(String(64))
    via_ai: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ai_proposal_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("ai_proposals.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), default=utcnow)

    actor: Mapped[User | None] = relationship(lazy="joined")

    __table_args__ = (Index("ix_audit_logs_org_created", "organization_id", "created_at"),)


class AIProposal(UUIDPk, TenantScoped, Timestamps, Base):
    """AI output awaiting explicit human confirmation. Never applied automatically."""

    __tablename__ = "ai_proposals"

    project_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    source_issue_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("issues.id", ondelete="SET NULL"))
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    result: Mapped[dict | None] = mapped_column(JSONB)
    model: Mapped[str] = mapped_column(String(120), nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint("status IN ('pending','applied','rejected')", name="status_values"),
        ForeignKeyConstraint(
            ["project_id", "organization_id"], ["projects.id", "projects.organization_id"], ondelete="CASCADE"
        ),
    )
