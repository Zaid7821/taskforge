"""Workspace goals linked to projects; progress is derived from linked project progress."""

import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.errors import NotFound, ValidationFailed
from app.models import Goal, GoalProject, Project
from app.models.enums import WorkspaceRole
from app.services import audit
from app.services.access import Access
from app.services.projects import progress_for


def _linked(db: Session, goal_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[uuid.UUID]]:
    out: dict[uuid.UUID, list[uuid.UUID]] = {g: [] for g in goal_ids}
    for gid, pid in db.execute(
        select(GoalProject.goal_id, GoalProject.project_id).where(GoalProject.goal_id.in_(goal_ids))
    ):
        out[gid].append(pid)
    return out


def list_goals(db: Session, access: Access, workspace_id: uuid.UUID) -> list[dict]:
    access.require_workspace(workspace_id)
    goals = list(
        db.scalars(
            select(Goal).where(Goal.workspace_id == workspace_id).order_by(Goal.target_date.nulls_last(), Goal.title)
        )
    )
    links = _linked(db, [g.id for g in goals])
    readable = set(access.readable_project_ids(workspace_id))
    all_ids = list({pid for ids in links.values() for pid in ids if pid in readable})
    prog = progress_for(db, all_ids)
    projects = {p.id: p for p in db.scalars(select(Project).where(Project.id.in_(all_ids or [uuid.uuid4()])))}
    out = []
    for g in goals:
        visible = [pid for pid in links[g.id] if pid in readable]
        pct = round(sum(prog[p].percent for p in visible) / len(visible), 1) if visible else 0.0
        out.append(
            {
                "goal": g,
                "progress": pct,
                "projects": [
                    {
                        "id": str(p),
                        "key": projects[p].key,
                        "name": projects[p].name,
                        "color": projects[p].color,
                        "percent": prog[p].percent,
                        "health": projects[p].health.value,
                    }
                    for p in visible
                ],
            }
        )
    return out


def _set_projects(db: Session, access: Access, goal: Goal, project_ids: list[uuid.UUID]) -> None:
    for pid in project_ids:
        project = access.require_project(pid)
        if project.workspace_id != goal.workspace_id:
            raise ValidationFailed("Projects must be in the goal's workspace", code="invalid_project")
    db.execute(delete(GoalProject).where(GoalProject.goal_id == goal.id))
    for pid in dict.fromkeys(project_ids):
        db.add(GoalProject(organization_id=goal.organization_id, goal_id=goal.id, project_id=pid))


def create_goal(db: Session, access: Access, workspace_id: uuid.UUID, data: dict) -> Goal:
    ws = access.require_workspace(workspace_id, WorkspaceRole.member)
    goal = Goal(
        organization_id=ws.organization_id,
        workspace_id=ws.id,
        title=data["title"].strip(),
        description=data.get("description"),
        owner_id=data.get("owner_id") or access.actor.id,
        status=data.get("status") or "planned",
        target_date=data.get("target_date"),
    )
    db.add(goal)
    db.flush()
    _set_projects(db, access, goal, data.get("project_ids") or [])
    audit.record(db, access.actor, "goal.created", "goal", goal.id, ws.organization_id, {"title": goal.title})
    return goal


def update_goal(db: Session, access: Access, goal_id: uuid.UUID, changes: dict) -> Goal:
    goal = db.get(Goal, goal_id)
    if goal is None:
        raise NotFound("Goal not found")
    access.require_workspace(goal.workspace_id, WorkspaceRole.member)
    for f in ("title", "description", "status", "target_date", "owner_id"):
        if f in changes:
            setattr(goal, f, changes[f])
    if changes.get("project_ids") is not None:
        _set_projects(db, access, goal, changes["project_ids"])
    db.flush()
    db.expire(goal, ["owner"])
    return goal


def delete_goal(db: Session, access: Access, goal_id: uuid.UUID) -> None:
    goal = db.get(Goal, goal_id)
    if goal is None:
        raise NotFound("Goal not found")
    access.require_workspace(goal.workspace_id, WorkspaceRole.member)
    db.delete(goal)
