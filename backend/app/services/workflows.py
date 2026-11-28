"""Workflow administration: statuses, transitions, issue types. Project admins only."""

import uuid

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound, ValidationFailed
from app.models import Issue, IssueStatus, IssueType, Project, Workflow, WorkflowTransition
from app.models.enums import IssueKind, ProjectRole, StatusCategory
from app.realtime.events import emit
from app.services import audit
from app.services.access import Access


def _admin_project(access: Access, project_id: uuid.UUID) -> Project:
    return access.require_project(project_id, ProjectRole.admin)


def _status(db: Session, project: Project, status_id: uuid.UUID) -> IssueStatus:
    s = db.get(IssueStatus, status_id)
    if s is None or s.workflow_id != project.workflow_id:
        raise NotFound("Status not found")
    return s


def _changed(db, access, project, what: str, data: dict | None = None):
    audit.record(db, access.actor, f"workflow.{what}", "project", project.id, project.organization_id, data or {})
    emit(db, project.id, {"type": "config.changed"})


def set_enforcement(db: Session, access: Access, project_id: uuid.UUID, enforce: bool) -> Workflow:
    project = _admin_project(access, project_id)
    wf = db.get(Workflow, project.workflow_id)
    if enforce and not db.scalar(select(func.count()).where(WorkflowTransition.workflow_id == wf.id)):
        raise ValidationFailed("Define at least one transition before enforcing the workflow", code="no_transitions")
    wf.enforce_transitions = enforce
    _changed(db, access, project, "enforcement", {"enforce": enforce})
    return wf


def create_status(
    db: Session,
    access: Access,
    project_id: uuid.UUID,
    *,
    name: str,
    category: StatusCategory,
    color: str,
    wip_limit: int | None,
) -> IssueStatus:
    project = _admin_project(access, project_id)
    if db.scalar(
        select(IssueStatus.id).where(
            IssueStatus.workflow_id == project.workflow_id, func.lower(IssueStatus.name) == name.strip().lower()
        )
    ):
        raise Conflict("A status with this name already exists")
    pos = (
        db.scalar(select(func.max(IssueStatus.position)).where(IssueStatus.workflow_id == project.workflow_id)) or 0
    ) + 1
    st = IssueStatus(
        organization_id=project.organization_id,
        workflow_id=project.workflow_id,
        name=name.strip(),
        category=category,
        color=color,
        position=pos,
        wip_limit=wip_limit,
    )
    db.add(st)
    db.flush()
    _changed(db, access, project, "status_created", {"name": st.name})
    return st


def update_status(
    db: Session, access: Access, project_id: uuid.UUID, status_id: uuid.UUID, changes: dict
) -> IssueStatus:
    project = _admin_project(access, project_id)
    st = _status(db, project, status_id)
    if "category" in changes and changes["category"] != st.category:
        # Changing category affects resolution of existing issues; keep resolved_at consistent.
        new_cat = changes["category"]
        if new_cat == StatusCategory.done:
            db.execute(
                update(Issue)
                .where(Issue.status_id == st.id, Issue.resolved_at.is_(None))
                .values(resolved_at=func.now())
            )
        elif st.category == StatusCategory.done:
            db.execute(update(Issue).where(Issue.status_id == st.id).values(resolved_at=None))
    for f in ("name", "category", "color", "wip_limit"):
        if f in changes:
            setattr(st, f, changes[f].strip() if f == "name" else changes[f])
    _ensure_categories(db, project)
    _changed(db, access, project, "status_updated", {"status": st.name})
    return st


def reorder_statuses(db: Session, access: Access, project_id: uuid.UUID, ordered_ids: list[uuid.UUID]) -> None:
    project = _admin_project(access, project_id)
    current = {s.id: s for s in db.scalars(select(IssueStatus).where(IssueStatus.workflow_id == project.workflow_id))}
    if set(ordered_ids) != set(current) or len(ordered_ids) != len(current):
        raise ValidationFailed("Provide every status exactly once", code="invalid_order")
    for pos, sid in enumerate(ordered_ids):
        current[sid].position = pos
    _changed(db, access, project, "statuses_reordered")


def delete_status(
    db: Session, access: Access, project_id: uuid.UUID, status_id: uuid.UUID, replacement_id: uuid.UUID | None
) -> None:
    project = _admin_project(access, project_id)
    st = _status(db, project, status_id)
    count = db.scalar(select(func.count()).where(Issue.status_id == st.id)) or 0
    if count:
        if replacement_id is None:
            raise ValidationFailed(
                f"{count} issue(s) use this status; choose a replacement", code="replacement_required"
            )
        repl = _status(db, project, replacement_id)
        if repl.id == st.id:
            raise ValidationFailed("Replacement must be a different status", code="invalid_replacement")
        values = {"status_id": repl.id}
        if repl.category != StatusCategory.done:
            values["resolved_at"] = None
        db.execute(update(Issue).where(Issue.status_id == st.id).values(**values))
    db.execute(
        WorkflowTransition.__table__.delete().where(
            (WorkflowTransition.from_status_id == st.id) | (WorkflowTransition.to_status_id == st.id)
        )
    )
    db.delete(st)
    db.flush()
    _ensure_categories(db, project)
    _changed(db, access, project, "status_deleted", {"name": st.name, "moved_issues": count})


def _ensure_categories(db: Session, project: Project) -> None:
    cats = set(db.scalars(select(IssueStatus.category).where(IssueStatus.workflow_id == project.workflow_id)))
    if StatusCategory.todo not in cats or StatusCategory.done not in cats:
        raise ValidationFailed("A workflow needs at least one To-do and one Done status", code="missing_category")


def create_transition(db: Session, access: Access, project_id: uuid.UUID, data: dict) -> WorkflowTransition:
    project = _admin_project(access, project_id)
    to_status = _status(db, project, data["to_status_id"])
    from_id = data.get("from_status_id")
    if from_id is not None:
        _status(db, project, from_id)
        if from_id == to_status.id:
            raise ValidationFailed("A transition must change the status", code="invalid_transition")
    roles = [r for r in data.get("allowed_roles") or [] if r in {r.value for r in ProjectRole}]
    if not roles:
        raise ValidationFailed("Select at least one role", code="invalid_roles")
    if db.scalar(
        select(WorkflowTransition.id).where(
            WorkflowTransition.workflow_id == project.workflow_id,
            WorkflowTransition.to_status_id == to_status.id,
            WorkflowTransition.from_status_id.is_(None)
            if from_id is None
            else WorkflowTransition.from_status_id == from_id,
        )
    ):
        raise Conflict("This transition already exists")
    t = WorkflowTransition(
        organization_id=project.organization_id,
        workflow_id=project.workflow_id,
        name=(data.get("name") or to_status.name).strip(),
        from_status_id=from_id,
        to_status_id=to_status.id,
        allowed_roles=roles,
        require_assignee=bool(data.get("require_assignee")),
        require_estimate=bool(data.get("require_estimate")),
        require_subtasks_done=bool(data.get("require_subtasks_done")),
    )
    db.add(t)
    db.flush()
    _changed(db, access, project, "transition_created", {"name": t.name})
    return t


def update_transition(
    db: Session, access: Access, project_id: uuid.UUID, transition_id: uuid.UUID, changes: dict
) -> WorkflowTransition:
    project = _admin_project(access, project_id)
    t = db.get(WorkflowTransition, transition_id)
    if t is None or t.workflow_id != project.workflow_id:
        raise NotFound("Transition not found")
    if "allowed_roles" in changes:
        roles = [r for r in changes["allowed_roles"] if r in {r.value for r in ProjectRole}]
        if not roles:
            raise ValidationFailed("Select at least one role", code="invalid_roles")
        t.allowed_roles = roles
    for f in ("name", "require_assignee", "require_estimate", "require_subtasks_done"):
        if f in changes and changes[f] is not None:
            setattr(t, f, changes[f])
    _changed(db, access, project, "transition_updated", {"name": t.name})
    return t


def delete_transition(db: Session, access: Access, project_id: uuid.UUID, transition_id: uuid.UUID) -> None:
    project = _admin_project(access, project_id)
    t = db.get(WorkflowTransition, transition_id)
    if t is None or t.workflow_id != project.workflow_id:
        raise NotFound("Transition not found")
    db.delete(t)
    db.flush()
    wf = db.get(Workflow, project.workflow_id)
    if wf.enforce_transitions and not db.scalar(select(func.count()).where(WorkflowTransition.workflow_id == wf.id)):
        wf.enforce_transitions = False
    _changed(db, access, project, "transition_deleted", {"name": t.name})


def create_type(
    db: Session, access: Access, project_id: uuid.UUID, name: str, kind: IssueKind, color: str
) -> IssueType:
    project = _admin_project(access, project_id)
    if db.scalar(
        select(IssueType.id).where(IssueType.project_id == project.id, func.lower(IssueType.name) == name.lower())
    ):
        raise Conflict("An issue type with this name already exists")
    pos = (db.scalar(select(func.max(IssueType.position)).where(IssueType.project_id == project.id)) or 0) + 1
    t = IssueType(
        organization_id=project.organization_id,
        project_id=project.id,
        name=name.strip(),
        kind=kind,
        color=color,
        position=pos,
    )
    db.add(t)
    db.flush()
    _changed(db, access, project, "type_created", {"name": t.name})
    return t


def update_type(
    db: Session, access: Access, project_id: uuid.UUID, type_id: uuid.UUID, name: str | None, color: str | None
) -> IssueType:
    project = _admin_project(access, project_id)
    t = db.get(IssueType, type_id)
    if t is None or t.project_id != project.id:
        raise NotFound("Issue type not found")
    if name:
        t.name = name.strip()
    if color:
        t.color = color
    _changed(db, access, project, "type_updated", {"name": t.name})
    return t


def delete_type(db: Session, access: Access, project_id: uuid.UUID, type_id: uuid.UUID) -> None:
    project = _admin_project(access, project_id)
    t = db.get(IssueType, type_id)
    if t is None or t.project_id != project.id:
        raise NotFound("Issue type not found")
    if db.scalar(select(func.count()).where(Issue.type_id == t.id)):
        raise ValidationFailed("Issues still use this type", code="type_in_use")
    if db.scalar(select(func.count()).where(IssueType.project_id == project.id, IssueType.kind == t.kind)) <= 1:
        raise ValidationFailed(f"Keep at least one {t.kind.value} type", code="last_of_kind")
    db.delete(t)
    _changed(db, access, project, "type_deleted", {"name": t.name})
