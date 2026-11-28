"""Issue lifecycle: create, update, move/rank, sprint membership, delete, queries."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.errors import Forbidden, NotFound, ValidationFailed
from app.core.ranking import rank_after, rank_between
from app.models import (
    Issue,
    IssueActivity,
    IssueComment,
    IssueLabel,
    IssueLabelLink,
    IssuePriority,
    IssueStatus,
    IssueType,
    IssueWatcher,
    Project,
    Sprint,
    SprintIssue,
    User,
)
from app.models.enums import PROJECT_ROLE_RANK, IssueKind, ProjectRole, ProjectStatus, SprintState, StatusCategory
from app.realtime.events import emit
from app.services import audit
from app.services.access import Access
from app.services.filters import compile_filter, compile_sort
from app.services.notify import notify
from app.services.projects import user_project_role
from app.services.workflow_rules import status_in_workflow, validate_transition

UNSET: Any = object()


def _now() -> datetime:
    return datetime.now(UTC)


def _ensure_writable(project: Project) -> None:
    if project.status == ProjectStatus.archived:
        raise ValidationFailed("This project is archived and read-only", code="project_archived")


@dataclass
class _Ctx:
    db: Session
    access: Access
    project: Project
    role: ProjectRole


def _ctx(db: Session, access: Access, project: Project, min_role=ProjectRole.member) -> _Ctx:
    role = access.check_project(project, min_role)
    _ensure_writable(project)
    return _Ctx(db, access, project, role)


# ---------------------------------------------------------------------------- validation helpers


def _type(c: _Ctx, type_id) -> IssueType:
    t = c.db.get(IssueType, type_id)
    if t is None or t.project_id != c.project.id:
        raise ValidationFailed("Issue type does not belong to this project", code="invalid_type")
    return t


def _priority(c: _Ctx, priority_id) -> IssuePriority:
    p = c.db.get(IssuePriority, priority_id)
    if p is None or p.organization_id != c.project.organization_id:
        raise ValidationFailed("Invalid priority", code="invalid_priority")
    return p


def _assignee(c: _Ctx, user_id) -> User | None:
    if user_id is None:
        return None
    role = user_project_role(c.db, user_id, c.project)
    if role is None or PROJECT_ROLE_RANK[role] < PROJECT_ROLE_RANK[ProjectRole.member]:
        raise ValidationFailed("Assignee must be a project member who can edit issues", code="invalid_assignee")
    return c.db.get(User, user_id)


def _labels(c: _Ctx, label_ids) -> list[IssueLabel]:
    ids = list(dict.fromkeys(label_ids))
    if not ids:
        return []
    labels = c.db.scalars(select(IssueLabel).where(IssueLabel.id.in_(ids))).all()
    if len(labels) != len(ids) or any(lbl.workspace_id != c.project.workspace_id for lbl in labels):
        raise ValidationFailed("Labels must belong to this workspace", code="invalid_label")
    return list(labels)


def _sprint(c: _Ctx, sprint_id) -> Sprint | None:
    if sprint_id is None:
        return None
    s = c.db.get(Sprint, sprint_id)
    if s is None or s.project_id != c.project.id:
        raise ValidationFailed("Sprint does not belong to this project", code="invalid_sprint")
    if s.state == SprintState.completed:
        raise ValidationFailed("Cannot add issues to a completed sprint", code="sprint_completed")
    return s


def _parent(c: _Ctx, parent_id, child_kind: IssueKind, child_id=None) -> Issue | None:
    if parent_id is None:
        if child_kind == IssueKind.subtask:
            raise ValidationFailed("A subtask needs a parent issue", code="parent_required")
        return None
    parent = c.db.get(Issue, parent_id)
    if parent is None or parent.project_id != c.project.id:
        raise ValidationFailed("Parent must be an issue in the same project", code="invalid_parent")
    if child_id is not None and parent.id == child_id:
        raise ValidationFailed("An issue cannot be its own parent", code="invalid_parent")
    pkind = c.db.get(IssueType, parent.type_id).kind
    if child_kind == IssueKind.epic:
        raise ValidationFailed("Epics cannot have a parent", code="invalid_parent")
    if child_kind == IssueKind.subtask:
        if pkind in (IssueKind.subtask, IssueKind.epic):
            raise ValidationFailed("A subtask's parent must be a story, task or bug", code="invalid_parent")
    elif pkind != IssueKind.epic:
        raise ValidationFailed("Stories, tasks and bugs can only be parented by an epic", code="invalid_parent")
    # Cycle guard (defensive; the kind rules already prevent cycles).
    seen, cur = set(), parent
    while cur is not None and cur.parent_id is not None:
        if cur.parent_id == child_id or cur.parent_id in seen:
            raise ValidationFailed("This would create a parent cycle", code="invalid_parent")
        seen.add(cur.parent_id)
        cur = c.db.get(Issue, cur.parent_id)
    return parent


def _activity(c: _Ctx, issue: Issue, action: str, field=None, old=None, new=None, meta=None) -> None:
    actor = c.access.actor
    c.db.add(
        IssueActivity(
            organization_id=issue.organization_id,
            issue_id=issue.id,
            project_id=issue.project_id,
            actor_id=actor.id,
            action=action,
            field=field,
            old_value=None if old is None else str(old)[:2000],
            new_value=None if new is None else str(new)[:2000],
            meta=meta or {},
            via_ai=actor.via_ai,
        )
    )


def watch(db: Session, issue: Issue, user_id) -> None:
    if user_id is None:
        return
    exists = db.scalar(
        select(IssueWatcher.id).where(IssueWatcher.issue_id == issue.id, IssueWatcher.user_id == user_id)
    )
    if not exists:
        db.add(IssueWatcher(organization_id=issue.organization_id, issue_id=issue.id, user_id=user_id))


def watcher_ids(db: Session, issue_id) -> list[uuid.UUID]:
    return list(db.scalars(select(IssueWatcher.user_id).where(IssueWatcher.issue_id == issue_id)))


def _default_status(c: _Ctx) -> IssueStatus:
    s = c.db.scalar(
        select(IssueStatus)
        .where(IssueStatus.workflow_id == c.project.workflow_id, IssueStatus.category == StatusCategory.todo)
        .order_by(IssueStatus.position)
        .limit(1)
    ) or c.db.scalar(
        select(IssueStatus)
        .where(IssueStatus.workflow_id == c.project.workflow_id)
        .order_by(IssueStatus.position)
        .limit(1)
    )
    if s is None:
        raise ValidationFailed("The project's workflow has no statuses", code="no_statuses")
    return s


def _max_rank(db: Session, project_id) -> str | None:
    return db.scalar(select(func.max(Issue.rank)).where(Issue.project_id == project_id))


# ---------------------------------------------------------------------------- sprint membership


def _set_sprint(c: _Ctx, issue: Issue, sprint: Sprint | None, cascade_subtasks: bool = True) -> None:
    if issue.sprint_id == (sprint.id if sprint else None):
        return
    now = _now()
    old = c.db.get(Sprint, issue.sprint_id) if issue.sprint_id else None
    if old is not None:
        c.db.execute(
            update(SprintIssue)
            .where(SprintIssue.sprint_id == old.id, SprintIssue.issue_id == issue.id, SprintIssue.removed_at.is_(None))
            .values(removed_at=now)
        )
    if sprint is not None:
        c.db.add(
            SprintIssue(
                organization_id=issue.organization_id,
                sprint_id=sprint.id,
                issue_id=issue.id,
                added_at=now,
                added_after_start=sprint.state == SprintState.active,
            )
        )
    issue.sprint_id = sprint.id if sprint else None
    _activity(
        c,
        issue,
        "updated",
        "sprint",
        old.name if old else None,
        sprint.name if sprint else None,
        {"from_id": str(old.id) if old else None, "to_id": str(sprint.id) if sprint else None},
    )
    if cascade_subtasks:
        subtask_type_ids = select(IssueType.id).where(IssueType.kind == IssueKind.subtask)
        for child in c.db.scalars(
            select(Issue).where(Issue.parent_id == issue.id, Issue.type_id.in_(subtask_type_ids))
        ):
            _set_sprint(c, child, sprint, cascade_subtasks=False)


# ---------------------------------------------------------------------------- status changes


def _apply_status(c: _Ctx, issue: Issue, status: IssueStatus) -> bool:
    if status.id == issue.status_id:
        return False
    validate_transition(c.db, c.project, issue, status, c.role)
    old = c.db.get(IssueStatus, issue.status_id)
    issue.status_id = status.id
    if status.category == StatusCategory.done and issue.resolved_at is None:
        issue.resolved_at = _now()
    elif status.category != StatusCategory.done:
        issue.resolved_at = None
    _activity(
        c,
        issue,
        "transitioned",
        "status",
        old.name if old else None,
        status.name,
        {
            "from_id": str(old.id) if old else None,
            "to_id": str(status.id),
            "from_category": old.category.value if old else None,
            "to_category": status.category.value,
        },
    )
    notify(
        c.db,
        c.access.actor,
        watcher_ids(c.db, issue.id),
        "status_changed",
        issue,
        f"{issue.key} moved to {status.name}",
        issue.summary,
    )
    return True


# ---------------------------------------------------------------------------- create


def create_issue(db: Session, access: Access, project_id: uuid.UUID, data: dict[str, Any]) -> Issue:
    project = access.require_project(project_id)
    c = _ctx(db, access, project)
    itype = (
        _type(c, data["type_id"])
        if data.get("type_id")
        else db.scalar(select(IssueType).where(IssueType.project_id == project.id, IssueType.kind == IssueKind.task))
    )
    if itype is None:
        raise ValidationFailed("Issue type is required", code="invalid_type")
    status = status_in_workflow(db, project, data["status_id"]) if data.get("status_id") else _default_status(c)
    priority = (
        _priority(c, data["priority_id"])
        if data.get("priority_id")
        else db.scalar(
            select(IssuePriority).where(
                IssuePriority.organization_id == project.organization_id, IssuePriority.level == 2
            )
        )
    )
    assignee = _assignee(c, data.get("assignee_id"))
    labels = _labels(c, data.get("label_ids") or [])
    parent = _parent(c, data.get("parent_id"), itype.kind)
    sprint = _sprint(c, data.get("sprint_id"))
    if sprint is None and parent is not None and itype.kind == IssueKind.subtask and parent.sprint_id:
        sprint = db.get(Sprint, parent.sprint_id)
    if data.get("start_date") and data.get("due_date") and data["due_date"] < data["start_date"]:
        raise ValidationFailed("Due date must be on or after the start date", code="invalid_dates")

    number = db.execute(
        update(Project)
        .where(Project.id == project.id)
        .values(issue_counter=Project.issue_counter + 1)
        .returning(Project.issue_counter)
    ).scalar_one()
    issue = Issue(
        organization_id=project.organization_id,
        project_id=project.id,
        number=number,
        key=f"{project.key}-{number}",
        type_id=itype.id,
        status_id=status.id,
        priority_id=priority.id,
        summary=data["summary"].strip(),
        description=data.get("description"),
        assignee_id=assignee.id if assignee else None,
        reporter_id=access.actor.id,
        parent_id=parent.id if parent else None,
        story_points=data.get("story_points"),
        start_date=data.get("start_date"),
        due_date=data.get("due_date"),
        rank=rank_after(_max_rank(db, project.id)),
        resolved_at=_now() if status.category == StatusCategory.done else None,
        created_by_ai=access.actor.via_ai,
    )
    issue.labels = labels
    db.add(issue)
    db.flush()
    _activity(
        c,
        issue,
        "created",
        meta={
            "status_id": str(status.id),
            "category": status.category.value,
            "points": str(issue.story_points) if issue.story_points is not None else None,
        },
    )
    if sprint is not None:
        _set_sprint(c, issue, sprint, cascade_subtasks=False)
    watch(c.db, issue, access.actor.id)
    if assignee:
        watch(c.db, issue, assignee.id)
        notify(
            db,
            access.actor,
            [assignee.id],
            "assigned",
            issue,
            f"{access.actor.user.full_name} assigned you {issue.key}",
            issue.summary,
        )
    audit.record(db, access.actor, "issue.created", "issue", issue.id, issue.organization_id, {"key": issue.key})
    emit(db, project.id, {"type": "issue.created", "issue_id": str(issue.id), "key": issue.key})
    return issue


# ---------------------------------------------------------------------------- update


def update_issue(db: Session, access: Access, issue_id: uuid.UUID, changes: dict[str, Any]) -> Issue:
    issue, project = access.require_issue(issue_id, for_update=True)
    c = _ctx(db, access, project)
    changed: list[str] = []

    if "summary" in changes and changes["summary"] is not None and changes["summary"].strip() != issue.summary:
        new = changes["summary"].strip()
        _activity(c, issue, "updated", "summary", issue.summary, new)
        issue.summary = new
        changed.append("summary")

    if "description" in changes and changes["description"] != issue.description:
        _activity(c, issue, "updated", "description", None, None)
        issue.description = changes["description"]
        changed.append("description")

    if "type_id" in changes and changes["type_id"] and changes["type_id"] != issue.type_id:
        new_t = _type(c, changes["type_id"])
        old_t = db.get(IssueType, issue.type_id)
        if new_t.kind == IssueKind.epic:
            if issue.parent_id:
                raise ValidationFailed("Remove the parent before converting to an epic", code="invalid_parent")
        else:
            if old_t.kind == IssueKind.epic and db.scalar(select(func.count()).where(Issue.parent_id == issue.id)):
                raise ValidationFailed("This epic still has child issues", code="has_children")
            _parent(c, issue.parent_id, new_t.kind, issue.id)  # re-validate hierarchy for the new kind
        _activity(c, issue, "updated", "type", old_t.name, new_t.name)
        issue.type_id = new_t.id
        changed.append("type")

    if "priority_id" in changes and changes["priority_id"] and changes["priority_id"] != issue.priority_id:
        new_p = _priority(c, changes["priority_id"])
        old_p = db.get(IssuePriority, issue.priority_id)
        _activity(c, issue, "updated", "priority", old_p.name if old_p else None, new_p.name)
        issue.priority_id = new_p.id
        changed.append("priority")

    if "assignee_id" in changes and changes["assignee_id"] != issue.assignee_id:
        new_a = _assignee(c, changes["assignee_id"])
        old_a = db.get(User, issue.assignee_id) if issue.assignee_id else None
        _activity(
            c,
            issue,
            "updated",
            "assignee",
            old_a.full_name if old_a else None,
            new_a.full_name if new_a else None,
            {"from_id": str(old_a.id) if old_a else None, "to_id": str(new_a.id) if new_a else None},
        )
        issue.assignee_id = new_a.id if new_a else None
        if new_a:
            watch(c.db, issue, new_a.id)
            notify(
                db,
                access.actor,
                [new_a.id],
                "assigned",
                issue,
                f"{access.actor.user.full_name} assigned you {issue.key}",
                issue.summary,
            )
        changed.append("assignee")

    if "label_ids" in changes and changes["label_ids"] is not None:
        new_labels = _labels(c, changes["label_ids"])
        old_names = sorted(lbl.name for lbl in issue.labels)
        new_names = sorted(lbl.name for lbl in new_labels)
        if old_names != new_names:
            _activity(c, issue, "updated", "labels", ", ".join(old_names) or None, ", ".join(new_names) or None)
            issue.labels = new_labels
            changed.append("labels")

    if "parent_id" in changes and changes["parent_id"] != issue.parent_id:
        kind = db.get(IssueType, issue.type_id).kind
        new_parent = _parent(c, changes["parent_id"], kind, issue.id)
        old_parent = db.get(Issue, issue.parent_id) if issue.parent_id else None
        _activity(
            c,
            issue,
            "updated",
            "parent",
            old_parent.key if old_parent else None,
            new_parent.key if new_parent else None,
        )
        issue.parent_id = new_parent.id if new_parent else None
        changed.append("parent")

    if "story_points" in changes and changes["story_points"] != issue.story_points:
        _activity(c, issue, "updated", "story_points", issue.story_points, changes["story_points"])
        issue.story_points = changes["story_points"]
        changed.append("story_points")

    for field in ("start_date", "due_date"):
        if field in changes and changes[field] != getattr(issue, field):
            _activity(c, issue, "updated", field, getattr(issue, field), changes[field])
            setattr(issue, field, changes[field])
            changed.append(field)
    if issue.start_date and issue.due_date and issue.due_date < issue.start_date:
        raise ValidationFailed("Due date must be on or after the start date", code="invalid_dates")

    if "sprint_id" in changes and changes["sprint_id"] != issue.sprint_id:
        if db.get(IssueType, issue.type_id).kind == IssueKind.subtask:
            raise ValidationFailed("Subtasks follow their parent's sprint", code="subtask_sprint")
        _set_sprint(c, issue, _sprint(c, changes["sprint_id"]))
        changed.append("sprint")

    if "status_id" in changes and changes["status_id"]:
        if _apply_status(c, issue, status_in_workflow(db, project, changes["status_id"])):
            changed.append("status")

    if changed:
        issue.updated_at = _now()
        emit(db, project.id, {"type": "issue.updated", "issue_id": str(issue.id), "key": issue.key, "fields": changed})
    _refresh_relationships(db, issue)
    return issue


def _refresh_relationships(db: Session, issue: Issue) -> None:
    """FK columns changed; reload the eager relationships so responses reflect them."""
    db.flush()
    db.expire(issue, ["assignee", "reporter", "status", "priority", "type"])


def move_issue(
    db: Session,
    access: Access,
    issue_id: uuid.UUID,
    *,
    status_id=None,
    prev_id=None,
    next_id=None,
    sprint_id=None,
    set_sprint=False,
) -> Issue:
    """Board/backlog drag: optional status change, optional sprint change, then rank between neighbours."""
    issue, project = access.require_issue(issue_id, for_update=True)
    c = _ctx(db, access, project)
    if status_id and status_id != issue.status_id:
        _apply_status(c, issue, status_in_workflow(db, project, status_id))
    if set_sprint and sprint_id != issue.sprint_id:
        if db.get(IssueType, issue.type_id).kind == IssueKind.subtask:
            raise ValidationFailed("Subtasks follow their parent's sprint", code="subtask_sprint")
        _set_sprint(c, issue, _sprint(c, sprint_id))

    def neighbour(nid):
        if nid is None:
            return None
        n = db.get(Issue, nid)
        if n is None or n.project_id != project.id or n.id == issue.id:
            raise ValidationFailed("Invalid neighbour issue", code="invalid_neighbour")
        return n.rank

    prev_rank, next_rank = neighbour(prev_id), neighbour(next_id)
    if prev_rank is not None or next_rank is not None:
        if prev_rank is not None and next_rank is not None and prev_rank >= next_rank:
            # Duplicate ranks (e.g. concurrent appends): nudge the follower out of the way.
            next_rank = None
        issue.rank = rank_between(prev_rank, next_rank)
    issue.updated_at = _now()
    emit(db, project.id, {"type": "issue.moved", "issue_id": str(issue.id), "key": issue.key})
    _refresh_relationships(db, issue)
    return issue


def delete_issue(db: Session, access: Access, issue_id: uuid.UUID) -> None:
    issue, project = access.require_issue(issue_id)
    role = access.check_project(project, ProjectRole.member)
    _ensure_writable(project)
    if role != ProjectRole.admin and issue.reporter_id != access.actor.id:
        raise Forbidden("Only project admins or the reporter can delete an issue")
    # Children are detached rather than deleted, except subtasks which belong to their parent.
    for child in db.scalars(select(Issue).where(Issue.parent_id == issue.id)).unique().all():
        if child.type.kind == IssueKind.subtask:
            db.delete(child)
        else:
            child.parent_id = None
    audit.record(
        db,
        access.actor,
        "issue.deleted",
        "issue",
        issue.id,
        issue.organization_id,
        {"key": issue.key, "summary": issue.summary},
    )
    emit(db, project.id, {"type": "issue.deleted", "issue_id": str(issue.id), "key": issue.key})
    db.delete(issue)


def bulk_update(db: Session, access: Access, issue_ids: list[uuid.UUID], changes: dict[str, Any]) -> list[Issue]:
    return [update_issue(db, access, iid, changes) for iid in issue_ids]


# ---------------------------------------------------------------------------- queries


def get_by_key(db: Session, access: Access, org_id: uuid.UUID, key: str) -> Issue:
    access.require_org(org_id)
    issue = db.scalar(select(Issue).where(Issue.organization_id == org_id, Issue.key == key.upper()))
    if issue is None:
        raise NotFound("Issue not found")
    access.require_issue(issue.id)
    return issue


def counts_for(db: Session, issue_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict[str, int]]:
    out: dict[uuid.UUID, dict[str, int]] = {
        i: {"child_count": 0, "child_done_count": 0, "comment_count": 0} for i in issue_ids
    }
    if not issue_ids:
        return out
    for pid, total, done in db.execute(
        select(Issue.parent_id, func.count(), func.count().filter(IssueStatus.category == StatusCategory.done))
        .join(IssueStatus, IssueStatus.id == Issue.status_id)
        .where(Issue.parent_id.in_(issue_ids))
        .group_by(Issue.parent_id)
    ):
        out[pid]["child_count"] = total
        out[pid]["child_done_count"] = done
    for iid, n in db.execute(
        select(IssueComment.issue_id, func.count())
        .where(IssueComment.issue_id.in_(issue_ids))
        .group_by(IssueComment.issue_id)
    ):
        out[iid]["comment_count"] = n
    return out


def search(
    db: Session,
    access: Access,
    *,
    project_ids: list[uuid.UUID],
    filter_: dict | None,
    sort: list | None,
    limit: int,
    offset: int,
) -> tuple[list[Issue], int]:
    if not project_ids:
        return [], 0
    where = [Issue.project_id.in_(project_ids), compile_filter(filter_, access.actor.id)]
    total = db.scalar(select(func.count()).select_from(Issue).where(*where)) or 0
    items = (
        db.scalars(select(Issue).where(*where).order_by(*compile_sort(sort)).limit(limit).offset(offset)).unique().all()
    )
    return list(items), total


def activity(db: Session, access: Access, issue_id: uuid.UUID) -> list[IssueActivity]:
    access.require_issue(issue_id)
    return list(
        db.scalars(
            select(IssueActivity)
            .where(IssueActivity.issue_id == issue_id)
            .order_by(IssueActivity.created_at, IssueActivity.id)
        )
    )


def set_watching(db: Session, access: Access, issue_id: uuid.UUID, watching: bool) -> None:
    issue, _ = access.require_issue(issue_id)
    w = db.scalar(
        select(IssueWatcher).where(IssueWatcher.issue_id == issue.id, IssueWatcher.user_id == access.actor.id)
    )
    if watching and w is None:
        db.add(IssueWatcher(organization_id=issue.organization_id, issue_id=issue.id, user_id=access.actor.id))
    elif not watching and w is not None:
        db.delete(w)


def create_label(db: Session, access: Access, workspace_id: uuid.UUID, name: str, color: str) -> IssueLabel:
    from app.models.enums import WorkspaceRole

    ws = access.require_workspace(workspace_id, WorkspaceRole.member)
    if db.scalar(
        select(IssueLabel.id).where(IssueLabel.workspace_id == ws.id, func.lower(IssueLabel.name) == name.lower())
    ):
        from app.core.errors import Conflict

        raise Conflict("A label with this name already exists")
    lbl = IssueLabel(organization_id=ws.organization_id, workspace_id=ws.id, name=name.strip(), color=color)
    db.add(lbl)
    db.flush()
    return lbl


def remove_label_link(db: Session, label_id: uuid.UUID) -> None:
    db.execute(IssueLabelLink.__table__.delete().where(IssueLabelLink.label_id == label_id))
