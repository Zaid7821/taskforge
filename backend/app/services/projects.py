"""Projects: templates, membership, configuration, health updates, progress."""

import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound, ValidationFailed
from app.models import (
    Issue,
    IssueLabel,
    IssuePriority,
    IssueStatus,
    IssueType,
    OrganizationMember,
    Project,
    ProjectMember,
    ProjectUpdate,
    Sprint,
    User,
    Workflow,
    WorkflowTransition,
)
from app.models.enums import (
    IssueKind,
    OrgRole,
    ProjectHealth,
    ProjectRole,
    ProjectStatus,
    ProjectTemplate,
    ProjectVisibility,
    SprintState,
    StatusCategory,
    WorkspaceRole,
)
from app.services import audit
from app.services.access import Access, Actor

TEMPLATE_STATUSES: dict[ProjectTemplate, list[tuple[str, StatusCategory, str, int | None]]] = {
    ProjectTemplate.scrum: [
        ("To Do", StatusCategory.todo, "#94a3b8", None),
        ("In Progress", StatusCategory.in_progress, "#3b82f6", None),
        ("In Review", StatusCategory.in_progress, "#a855f7", None),
        ("Done", StatusCategory.done, "#22c55e", None),
    ],
    ProjectTemplate.kanban: [
        ("Backlog", StatusCategory.todo, "#94a3b8", None),
        ("Ready", StatusCategory.todo, "#64748b", None),
        ("In Progress", StatusCategory.in_progress, "#3b82f6", 5),
        ("Review", StatusCategory.in_progress, "#a855f7", 3),
        ("Done", StatusCategory.done, "#22c55e", None),
    ],
}
DEFAULT_TYPES = [
    ("Epic", IssueKind.epic, "#8b5cf6"),
    ("Story", IssueKind.story, "#22c55e"),
    ("Task", IssueKind.task, "#3b82f6"),
    ("Bug", IssueKind.bug, "#ef4444"),
    ("Subtask", IssueKind.subtask, "#64748b"),
]


@dataclass
class Progress:
    total: int = 0
    done: int = 0
    in_progress: int = 0
    total_points: float = 0.0
    done_points: float = 0.0

    @property
    def percent(self) -> float:
        if self.total_points > 0:
            return round(100 * self.done_points / self.total_points, 1)
        return round(100 * self.done / self.total, 1) if self.total else 0.0


def progress_for(db: Session, project_ids: list[uuid.UUID]) -> dict[uuid.UUID, Progress]:
    """Issue/point counts per project (epics excluded so they aren't double-counted)."""
    if not project_ids:
        return {}
    done = IssueStatus.category == StatusCategory.done
    rows = db.execute(
        select(
            Issue.project_id,
            func.count(),
            func.count().filter(done),
            func.count().filter(IssueStatus.category == StatusCategory.in_progress),
            func.coalesce(func.sum(Issue.story_points), 0),
            func.coalesce(func.sum(case((done, Issue.story_points), else_=0)), 0),
        )
        .select_from(Issue)
        .join(IssueStatus, IssueStatus.id == Issue.status_id)
        .join(IssueType, IssueType.id == Issue.type_id)
        .where(Issue.project_id.in_(project_ids), IssueType.kind != IssueKind.epic)
        .group_by(Issue.project_id)
    ).all()
    out = {pid: Progress() for pid in project_ids}
    for pid, total, d, ip, tp, dp in rows:
        out[pid] = Progress(total, d, ip, float(tp), float(dp))
    return out


def _seed_workflow(db: Session, org_id: uuid.UUID, template: ProjectTemplate, name: str) -> Workflow:
    wf = Workflow(organization_id=org_id, name=f"{name} workflow", enforce_transitions=False)
    db.add(wf)
    db.flush()
    for pos, (sname, cat, color, wip) in enumerate(TEMPLATE_STATUSES[template]):
        db.add(
            IssueStatus(
                organization_id=org_id,
                workflow_id=wf.id,
                name=sname,
                category=cat,
                color=color,
                position=pos,
                wip_limit=wip,
            )
        )
    db.flush()
    return wf


def validate_key(key: str) -> str:
    key = key.strip().upper()
    import re

    if not re.fullmatch(r"[A-Z][A-Z0-9]{1,9}", key):
        raise ValidationFailed(
            "Key must be 2–10 characters: a letter followed by letters or digits", code="invalid_key"
        )
    return key


def user_project_role(db: Session, user_id: uuid.UUID, project: Project) -> ProjectRole | None:
    user = db.get(User, user_id)
    if user is None:
        return None
    return Access(db, Actor(user=user)).project_role(project)


def create_project(
    db: Session,
    access: Access,
    workspace_id: uuid.UUID,
    *,
    name: str,
    key: str,
    template: ProjectTemplate,
    description: str | None = None,
    lead_id: uuid.UUID | None = None,
    team_id: uuid.UUID | None = None,
    visibility: ProjectVisibility = ProjectVisibility.workspace,
    start_date: date | None = None,
    target_date: date | None = None,
    icon: str = "rocket",
    color: str = "#6366f1",
) -> Project:
    ws = access.require_workspace(workspace_id, WorkspaceRole.member)
    if access.org_role(ws.organization_id) == OrgRole.guest:
        raise ValidationFailed("Guests cannot create projects", code="guest")
    key = validate_key(key)
    if db.scalar(select(Project.id).where(Project.organization_id == ws.organization_id, Project.key == key)):
        raise Conflict(f"Project key {key} is already used in this organization", code="key_taken")
    if start_date and target_date and target_date < start_date:
        raise ValidationFailed("Target date must be after start date", code="invalid_dates")
    wf = _seed_workflow(db, ws.organization_id, template, name)
    project = Project(
        organization_id=ws.organization_id,
        workspace_id=ws.id,
        key=key,
        name=name.strip(),
        description=description,
        template=template,
        visibility=visibility,
        lead_id=lead_id or access.actor.id,
        team_id=team_id,
        workflow_id=wf.id,
        start_date=start_date,
        target_date=target_date,
        icon=icon,
        color=color,
        created_by_id=access.actor.id,
    )
    db.add(project)
    db.flush()
    for pos, (tname, kind, tcolor) in enumerate(DEFAULT_TYPES):
        db.add(
            IssueType(
                organization_id=ws.organization_id,
                project_id=project.id,
                name=tname,
                kind=kind,
                color=tcolor,
                position=pos,
            )
        )
    db.add(
        ProjectMember(
            organization_id=ws.organization_id, project_id=project.id, user_id=access.actor.id, role=ProjectRole.admin
        )
    )
    if lead_id and lead_id != access.actor.id:
        if not db.scalar(
            select(OrganizationMember.id).where(
                OrganizationMember.organization_id == ws.organization_id, OrganizationMember.user_id == lead_id
            )
        ):
            raise ValidationFailed("Lead must be a member of the organization", code="invalid_lead")
        db.add(
            ProjectMember(
                organization_id=ws.organization_id, project_id=project.id, user_id=lead_id, role=ProjectRole.admin
            )
        )
    db.flush()
    audit.record(
        db,
        access.actor,
        "project.created",
        "project",
        project.id,
        project.organization_id,
        {"key": key, "template": template},
    )
    return project


def list_projects(
    db: Session, access: Access, workspace_id: uuid.UUID, include_archived: bool = False
) -> list[tuple[Project, ProjectRole]]:
    access.require_workspace(workspace_id)
    q = select(Project).where(Project.workspace_id == workspace_id).order_by(Project.name)
    if not include_archived:
        q = q.where(Project.status == ProjectStatus.active)
    out = []
    for p in db.scalars(q):
        role = access.project_role(p)
        if role is not None:
            out.append((p, role))
    return out


def get_project_by_key(db: Session, access: Access, workspace_id: uuid.UUID, key: str) -> Project:
    ws = access.require_workspace(workspace_id)
    project = db.scalar(
        select(Project).where(Project.organization_id == ws.organization_id, Project.key == key.upper())
    )
    if project is None or project.workspace_id != ws.id:
        raise NotFound("Project not found")
    access.check_project(project)
    return project


def update_project(db: Session, access: Access, project_id: uuid.UUID, changes: dict) -> Project:
    project = access.require_project(project_id, ProjectRole.admin)
    if "lead_id" in changes and changes["lead_id"] is not None:
        if user_project_role(db, changes["lead_id"], project) is None:
            raise ValidationFailed("Lead must have access to the project", code="invalid_lead")
    for field in (
        "name",
        "description",
        "lead_id",
        "team_id",
        "visibility",
        "start_date",
        "target_date",
        "icon",
        "color",
        "status",
    ):
        if field in changes:
            setattr(project, field, changes[field])
    if project.start_date and project.target_date and project.target_date < project.start_date:
        raise ValidationFailed("Target date must be after start date", code="invalid_dates")
    audit.record(
        db,
        access.actor,
        "project.updated",
        "project",
        project.id,
        project.organization_id,
        {k: str(v) for k, v in changes.items()},
    )
    return project


def delete_project(db: Session, access: Access, project_id: uuid.UUID) -> None:
    project = access.require_project(project_id, ProjectRole.admin)
    if not access.is_org_admin(project.organization_id):
        raise ValidationFailed("Only organization admins can delete projects; archive it instead", code="forbidden")
    wf_id = project.workflow_id
    audit.record(
        db, access.actor, "project.deleted", "project", project.id, project.organization_id, {"key": project.key}
    )
    db.delete(project)
    db.flush()
    wf = db.get(Workflow, wf_id)
    if wf is not None and not db.scalar(select(Project.id).where(Project.workflow_id == wf_id)):
        db.delete(wf)


# ---------------------------------------------------------------------------- members


def list_members(db: Session, access: Access, project_id: uuid.UUID) -> list[tuple[User, ProjectRole, bool]]:
    """Everyone with access: (user, effective role, explicit membership?)."""
    project = access.require_project(project_id)
    from app.models import WorkspaceMember

    explicit = {m.user_id: m for m in db.scalars(select(ProjectMember).where(ProjectMember.project_id == project.id))}
    candidates: set[uuid.UUID] = set(explicit)
    org_admins = db.scalars(
        select(OrganizationMember.user_id).where(
            OrganizationMember.organization_id == project.organization_id,
            OrganizationMember.role.in_([OrgRole.owner, OrgRole.admin]),
        )
    ).all()
    candidates.update(org_admins)
    if project.visibility == ProjectVisibility.workspace:
        candidates.update(
            db.scalars(select(WorkspaceMember.user_id).where(WorkspaceMember.workspace_id == project.workspace_id))
        )
    users = db.scalars(select(User).where(User.id.in_(candidates)).order_by(User.full_name)).all() if candidates else []
    out = []
    for u in users:
        role = user_project_role(db, u.id, project)
        if role is not None:
            out.append((u, role, u.id in explicit))
    return out


def set_member(db: Session, access: Access, project_id: uuid.UUID, user_id: uuid.UUID, role: ProjectRole) -> None:
    project = access.require_project(project_id, ProjectRole.admin)
    org_member = db.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == project.organization_id, OrganizationMember.user_id == user_id
        )
    )
    if org_member is None:
        raise ValidationFailed("User must belong to the organization", code="not_org_member")
    m = db.scalar(select(ProjectMember).where(ProjectMember.project_id == project.id, ProjectMember.user_id == user_id))
    if m is None:
        db.add(
            ProjectMember(organization_id=project.organization_id, project_id=project.id, user_id=user_id, role=role)
        )
    else:
        m.role = role
    audit.record(
        db,
        access.actor,
        "project.member_set",
        "user",
        user_id,
        project.organization_id,
        {"project": project.key, "role": role},
    )


def remove_member(db: Session, access: Access, project_id: uuid.UUID, user_id: uuid.UUID) -> None:
    project = access.require_project(project_id, ProjectRole.admin)
    m = db.scalar(select(ProjectMember).where(ProjectMember.project_id == project.id, ProjectMember.user_id == user_id))
    if m is None:
        raise NotFound("Member not found")
    if m.role == ProjectRole.admin:
        admins = db.scalar(
            select(func.count()).where(ProjectMember.project_id == project.id, ProjectMember.role == ProjectRole.admin)
        )
        if admins <= 1:
            raise ValidationFailed("A project needs at least one explicit admin", code="last_admin")
    db.delete(m)
    audit.record(
        db, access.actor, "project.member_removed", "user", user_id, project.organization_id, {"project": project.key}
    )


# ---------------------------------------------------------------------------- configuration


def project_config(db: Session, access: Access, project_id: uuid.UUID) -> dict:
    project = access.require_project(project_id)
    role = access.project_role(project)
    wf = db.get(Workflow, project.workflow_id)
    return {
        "project": project,
        "role": role,
        "workflow": wf,
        "statuses": list(
            db.scalars(
                select(IssueStatus).where(IssueStatus.workflow_id == project.workflow_id).order_by(IssueStatus.position)
            )
        ),
        "transitions": list(
            db.scalars(select(WorkflowTransition).where(WorkflowTransition.workflow_id == project.workflow_id))
        ),
        "types": list(
            db.scalars(select(IssueType).where(IssueType.project_id == project.id).order_by(IssueType.position))
        ),
        "priorities": list(
            db.scalars(
                select(IssuePriority)
                .where(IssuePriority.organization_id == project.organization_id)
                .order_by(IssuePriority.level.desc())
            )
        ),
        "labels": list(
            db.scalars(
                select(IssueLabel).where(IssueLabel.workspace_id == project.workspace_id).order_by(IssueLabel.name)
            )
        ),
        "members": list_members(db, access, project_id),
        "sprints": list(
            db.scalars(
                select(Sprint)
                .where(Sprint.project_id == project.id, Sprint.state != SprintState.completed)
                .order_by(Sprint.sequence)
            )
        ),
    }


# ---------------------------------------------------------------------------- health updates


def post_update(db: Session, access: Access, project_id: uuid.UUID, health: ProjectHealth, body: str) -> ProjectUpdate:
    project = access.require_project(project_id, ProjectRole.member)
    upd = ProjectUpdate(
        organization_id=project.organization_id,
        project_id=project.id,
        author_id=access.actor.id,
        health=health,
        body=body.strip(),
    )
    project.health = health
    db.add(upd)
    db.flush()
    audit.record(
        db, access.actor, "project.health_update", "project", project.id, project.organization_id, {"health": health}
    )
    return upd


def list_updates(db: Session, access: Access, project_id: uuid.UUID, limit: int = 20) -> list[ProjectUpdate]:
    access.require_project(project_id)
    return list(
        db.scalars(
            select(ProjectUpdate)
            .where(ProjectUpdate.project_id == project_id)
            .order_by(ProjectUpdate.created_at.desc())
            .limit(limit)
        )
    )
