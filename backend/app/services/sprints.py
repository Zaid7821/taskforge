"""Sprint lifecycle and backlog planning."""

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound, ValidationFailed
from app.models import Issue, IssueStatus, IssueType, Project, Sprint, SprintIssue
from app.models.enums import IssueKind, ProjectRole, SprintState, StatusCategory
from app.realtime.events import emit
from app.services import audit
from app.services import issues as issue_svc
from app.services.access import Access


def _now() -> datetime:
    return datetime.now(UTC)


def sprint_issue_query(sprint_id):
    return select(Issue).where(Issue.sprint_id == sprint_id)


def sprint_stats(db: Session, sprint_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict]:
    out = {sid: {"issue_count": 0, "done_count": 0, "points": 0.0, "done_points": 0.0} for sid in sprint_ids}
    if not sprint_ids:
        return out
    done = IssueStatus.category == StatusCategory.done
    rows = db.execute(
        select(
            Issue.sprint_id,
            func.count(),
            func.count().filter(done),
            func.coalesce(func.sum(Issue.story_points), 0),
            func.coalesce(func.sum(Issue.story_points).filter(done), 0),
        )
        .join(IssueStatus, IssueStatus.id == Issue.status_id)
        .where(Issue.sprint_id.in_(sprint_ids))
        .group_by(Issue.sprint_id)
    )
    for sid, n, d, p, dp in rows:
        out[sid] = {"issue_count": n, "done_count": d, "points": float(p), "done_points": float(dp)}
    return out


def list_sprints(db: Session, access: Access, project_id: uuid.UUID, include_completed: bool = True) -> list[Sprint]:
    access.require_project(project_id)
    q = select(Sprint).where(Sprint.project_id == project_id)
    if not include_completed:
        q = q.where(Sprint.state != SprintState.completed)
    return list(db.scalars(q.order_by(Sprint.sequence)))


def create_sprint(
    db: Session,
    access: Access,
    project_id: uuid.UUID,
    *,
    name: str | None,
    goal: str | None,
    start_date: date | None,
    end_date: date | None,
) -> Sprint:
    project = access.require_project(project_id, ProjectRole.member)
    issue_svc._ensure_writable(project)
    seq = (db.scalar(select(func.max(Sprint.sequence)).where(Sprint.project_id == project.id)) or 0) + 1
    if start_date and end_date and end_date < start_date:
        raise ValidationFailed("End date must be after start date", code="invalid_dates")
    sprint = Sprint(
        organization_id=project.organization_id,
        project_id=project.id,
        name=(name or f"{project.key} Sprint {seq}").strip(),
        goal=goal,
        start_date=start_date,
        end_date=end_date,
        sequence=seq,
    )
    db.add(sprint)
    db.flush()
    audit.record(
        db, access.actor, "sprint.created", "sprint", sprint.id, project.organization_id, {"name": sprint.name}
    )
    emit(db, project.id, {"type": "sprint.changed", "sprint_id": str(sprint.id)})
    return sprint


def update_sprint(db: Session, access: Access, sprint_id: uuid.UUID, changes: dict) -> Sprint:
    sprint, project = access.require_sprint(sprint_id, ProjectRole.member)
    if sprint.state == SprintState.completed:
        raise ValidationFailed("Completed sprints cannot be edited", code="sprint_completed")
    for f in ("name", "goal", "start_date", "end_date"):
        if f in changes:
            setattr(sprint, f, changes[f])
    if sprint.start_date and sprint.end_date and sprint.end_date < sprint.start_date:
        raise ValidationFailed("End date must be after start date", code="invalid_dates")
    emit(db, project.id, {"type": "sprint.changed", "sprint_id": str(sprint.id)})
    return sprint


def delete_sprint(db: Session, access: Access, sprint_id: uuid.UUID) -> None:
    sprint, project = access.require_sprint(sprint_id, ProjectRole.admin)
    if sprint.state != SprintState.planned:
        raise ValidationFailed("Only planned sprints can be deleted", code="sprint_not_planned")
    db.execute(update(Issue).where(Issue.sprint_id == sprint.id).values(sprint_id=None))
    audit.record(
        db, access.actor, "sprint.deleted", "sprint", sprint.id, project.organization_id, {"name": sprint.name}
    )
    emit(db, project.id, {"type": "sprint.changed", "sprint_id": str(sprint.id)})
    db.delete(sprint)


def start_sprint(
    db: Session,
    access: Access,
    sprint_id: uuid.UUID,
    *,
    start_date: date | None,
    end_date: date | None,
    goal: str | None,
) -> Sprint:
    sprint, project = access.require_sprint(sprint_id, ProjectRole.admin)
    issue_svc._ensure_writable(project)
    if sprint.state != SprintState.planned:
        raise ValidationFailed("Only planned sprints can be started", code="sprint_not_planned")
    if db.scalar(select(Sprint.id).where(Sprint.project_id == project.id, Sprint.state == SprintState.active)):
        raise Conflict("Another sprint is already active. Complete it first.", code="sprint_active_exists")
    today = _now().date()
    sprint.start_date = start_date or sprint.start_date or today
    sprint.end_date = end_date or sprint.end_date or sprint.start_date + timedelta(days=14)
    if sprint.end_date < sprint.start_date:
        raise ValidationFailed("End date must be after start date", code="invalid_dates")
    if goal is not None:
        sprint.goal = goal
    sprint.state = SprintState.active
    sprint.started_at = _now()
    sprint.committed_points = Decimal(str(sprint_stats(db, [sprint.id])[sprint.id]["points"]))
    try:
        db.flush()
    except IntegrityError as exc:  # partial unique index: concurrent start
        raise Conflict("Another sprint is already active", code="sprint_active_exists") from exc
    audit.record(
        db,
        access.actor,
        "sprint.started",
        "sprint",
        sprint.id,
        project.organization_id,
        {"committed_points": float(sprint.committed_points)},
    )
    emit(db, project.id, {"type": "sprint.changed", "sprint_id": str(sprint.id)})
    return sprint


def complete_sprint(db: Session, access: Access, sprint_id: uuid.UUID, move_to: str | uuid.UUID = "backlog") -> dict:
    """Complete the active sprint. Unfinished issues go to the backlog or a planned sprint."""
    sprint, project = access.require_sprint(sprint_id, ProjectRole.admin)
    if sprint.state != SprintState.active:
        raise ValidationFailed("Only the active sprint can be completed", code="sprint_not_active")
    target: Sprint | None = None
    if move_to != "backlog":
        target = db.get(Sprint, uuid.UUID(str(move_to)))
        if target is None or target.project_id != project.id or target.state != SprintState.planned:
            raise ValidationFailed(
                "Unfinished issues can only move to a planned sprint of this project", code="invalid_target"
            )
    now = _now()
    c = issue_svc._ctx(db, access, project, ProjectRole.admin)
    completed_points = Decimal(0)
    done_count = carried = 0
    issues = (
        db.scalars(
            select(Issue).join(IssueStatus, IssueStatus.id == Issue.status_id).where(Issue.sprint_id == sprint.id)
        )
        .unique()
        .all()
    )
    subtask_type_ids = set(
        db.scalars(select(IssueType.id).where(IssueType.project_id == project.id, IssueType.kind == IssueKind.subtask))
    )
    for issue in issues:
        status = db.get(IssueStatus, issue.status_id)
        row = db.scalar(
            select(SprintIssue).where(
                SprintIssue.sprint_id == sprint.id, SprintIssue.issue_id == issue.id, SprintIssue.removed_at.is_(None)
            )
        )
        if status.category == StatusCategory.done:
            done_count += 1
            completed_points += issue.story_points or 0
            if row:
                row.outcome = "completed"
                row.points_at_completion = issue.story_points
        else:
            carried += 1
            if row:
                row.outcome = "carried_over"
                row.points_at_completion = issue.story_points
            if issue.type_id not in subtask_type_ids:  # subtasks follow their parent via cascade
                issue_svc._set_sprint(c, issue, target)
    # Issues that finished in this sprint keep pointing at it as history; clear their live sprint link.
    for issue in issues:
        if issue.sprint_id == sprint.id:
            issue.sprint_id = None
    sprint.state = SprintState.completed
    sprint.completed_at = now
    sprint.completed_points = completed_points
    audit.record(
        db,
        access.actor,
        "sprint.completed",
        "sprint",
        sprint.id,
        project.organization_id,
        {"completed": done_count, "carried_over": carried, "completed_points": float(completed_points)},
    )
    emit(db, project.id, {"type": "sprint.changed", "sprint_id": str(sprint.id)})
    return {"completed_issues": done_count, "carried_over": carried, "completed_points": float(completed_points)}


def backlog(db: Session, access: Access, project_id: uuid.UUID) -> dict:
    project = access.require_project(project_id)
    non_plannable = select(IssueType.id).where(
        IssueType.project_id == project.id, IssueType.kind.in_([IssueKind.epic, IssueKind.subtask])
    )
    done_ids = select(IssueStatus.id).where(
        IssueStatus.workflow_id == project.workflow_id, IssueStatus.category == StatusCategory.done
    )
    sprints = list_sprints(db, access, project_id, include_completed=False)
    sprint_issues = {
        s.id: list(
            db.scalars(
                select(Issue)
                .where(Issue.sprint_id == s.id, Issue.type_id.not_in(non_plannable))
                .order_by(Issue.rank, Issue.number)
            ).unique()
        )
        for s in sprints
    }
    backlog_issues = list(
        db.scalars(
            select(Issue)
            .where(
                Issue.project_id == project.id,
                Issue.sprint_id.is_(None),
                Issue.type_id.not_in(non_plannable),
                Issue.status_id.not_in(done_ids),
            )
            .order_by(Issue.rank, Issue.number)
            .limit(1000)
        ).unique()
    )
    epics = list(
        db.scalars(
            select(Issue)
            .where(
                Issue.project_id == project.id,
                Issue.type_id.in_(
                    select(IssueType.id).where(IssueType.project_id == project.id, IssueType.kind == IssueKind.epic)
                ),
            )
            .order_by(Issue.rank)
        ).unique()
    )
    return {
        "project": project,
        "sprints": sprints,
        "sprint_issues": sprint_issues,
        "backlog": backlog_issues,
        "epics": epics,
    }


def sprint_report(db: Session, access: Access, sprint_id: uuid.UUID) -> dict:
    sprint, project = access.require_sprint(sprint_id)
    rows = (
        db.execute(
            select(SprintIssue, Issue)
            .join(Issue, Issue.id == SprintIssue.issue_id)
            .where(SprintIssue.sprint_id == sprint.id)
        )
        .unique()
        .all()
    )
    completed, not_completed, added, removed = [], [], [], []
    seen = set()
    for si, issue in rows:
        if si.added_after_start:
            added.append(issue)
        if si.removed_at is not None and si.outcome is None:
            removed.append(issue)
            continue
        if issue.id in seen:
            continue
        seen.add(issue.id)
        if sprint.state == SprintState.completed:
            (completed if si.outcome == "completed" else not_completed).append(issue)
        else:
            status = db.get(IssueStatus, issue.status_id)
            (completed if status.category == StatusCategory.done else not_completed).append(issue)
    return {
        "sprint": sprint,
        "completed": completed,
        "not_completed": not_completed,
        "added_after_start": added,
        "removed": removed,
    }


def get_project_for_sprint(db: Session, sprint: Sprint) -> Project:
    project = db.get(Project, sprint.project_id)
    if project is None:
        raise NotFound("Sprint not found")
    return project
