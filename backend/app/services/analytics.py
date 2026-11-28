"""Reporting computed from recorded data (issues, activity log, sprint membership history)."""

import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    Issue,
    IssueActivity,
    IssuePriority,
    IssueStatus,
    IssueType,
    Project,
    Sprint,
    SprintIssue,
    User,
)
from app.models.enums import IssueKind, ProjectHealth, SprintState, StatusCategory
from app.services.access import Access
from app.services.projects import progress_for

DONE = StatusCategory.done.value


def _end_of(d: date) -> datetime:
    return datetime.combine(d, time.max, tzinfo=UTC)


def _non_epic(project_id):
    return Issue.type_id.not_in(
        select(IssueType.id).where(IssueType.project_id == project_id, IssueType.kind == IssueKind.epic)
    )


# ---------------------------------------------------------------------------- burndown


def _category_timeline(db: Session, issue_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[tuple[datetime, str]]]:
    """(timestamp, status category) points per issue, starting with its creation category."""
    out: dict[uuid.UUID, list[tuple[datetime, str]]] = defaultdict(list)
    if not issue_ids:
        return out
    rows = db.execute(
        select(IssueActivity.issue_id, IssueActivity.created_at, IssueActivity.action, IssueActivity.meta)
        .where(
            IssueActivity.issue_id.in_(issue_ids),
            (IssueActivity.action == "created") | (IssueActivity.field == "status"),
        )
        .order_by(IssueActivity.created_at)
    ).all()
    for issue_id, at, action, meta in rows:
        cat = meta.get("category") if action == "created" else meta.get("to_category")
        if cat:
            out[issue_id].append((at, cat))
    return out


def _category_at(timeline: list[tuple[datetime, str]], t: datetime, fallback: str) -> str:
    cat = None
    for at, c in timeline:
        if at <= t:
            cat = c
        else:
            break
    return cat or fallback


def burndown(db: Session, access: Access, sprint_id: uuid.UUID) -> dict:
    sprint, _ = access.require_sprint(sprint_id)
    if sprint.state == SprintState.planned or not sprint.start_date or not sprint.end_date:
        return {"sprint_id": str(sprint.id), "days": [], "committed": None}
    rows = db.execute(
        select(
            SprintIssue.issue_id,
            SprintIssue.added_at,
            SprintIssue.removed_at,
            SprintIssue.outcome,
            Issue.story_points,
            IssueStatus.category,
        )
        .join(Issue, Issue.id == SprintIssue.issue_id)
        .join(IssueStatus, IssueStatus.id == Issue.status_id)
        .where(SprintIssue.sprint_id == sprint.id)
    ).all()
    timelines = _category_timeline(db, list({r.issue_id for r in rows}))
    today = datetime.now(UTC).date()
    days = []
    total_days = (sprint.end_date - sprint.start_date).days
    committed = float(sprint.committed_points) if sprint.committed_points is not None else None
    d = sprint.start_date
    while d <= sprint.end_date:
        t = _end_of(d)
        in_future = sprint.state == SprintState.active and d > today
        scope = remaining = 0.0
        if not in_future:
            for r in rows:
                if r.added_at > t or (r.removed_at is not None and r.removed_at <= t and r.outcome != "completed"):
                    continue
                pts = float(r.story_points or 0)
                scope += pts
                if _category_at(timelines.get(r.issue_id, []), t, r.category.value) != DONE:
                    remaining += pts
        start_scope = committed if committed is not None else (days[0]["scope"] if days else scope)
        elapsed = (d - sprint.start_date).days
        ideal = round(start_scope * (1 - elapsed / total_days), 1) if total_days > 0 else 0.0
        days.append(
            {
                "date": d.isoformat(),
                "remaining": None if in_future else round(remaining, 1),
                "scope": None if in_future else round(scope, 1),
                "ideal": ideal,
            }
        )
        d += timedelta(days=1)
    return {"sprint_id": str(sprint.id), "days": days, "committed": committed}


# ---------------------------------------------------------------------------- velocity


def velocity(db: Session, access: Access, project_id: uuid.UUID, limit: int = 8) -> dict:
    access.require_project(project_id)
    sprints = list(
        db.scalars(
            select(Sprint)
            .where(Sprint.project_id == project_id, Sprint.state == SprintState.completed)
            .order_by(Sprint.completed_at.desc())
            .limit(limit)
        )
    )[::-1]
    items = [
        {
            "sprint_id": str(s.id),
            "name": s.name,
            "committed": float(s.committed_points or 0),
            "completed": float(s.completed_points or 0),
        }
        for s in sprints
    ]
    avg = round(sum(i["completed"] for i in items) / len(items), 1) if items else 0.0
    return {"sprints": items, "average": avg}


# ---------------------------------------------------------------------------- distributions & workload


def _distribution(db: Session, project: Project) -> dict:
    base = [Issue.project_id == project.id, _non_epic(project.id)]
    by_status = db.execute(
        select(IssueStatus.id, IssueStatus.name, IssueStatus.color, IssueStatus.category, func.count(Issue.id))
        .join(Issue, (Issue.status_id == IssueStatus.id) & base[0] & base[1], isouter=True)
        .where(IssueStatus.workflow_id == project.workflow_id)
        .group_by(IssueStatus.id)
        .order_by(IssueStatus.position)
    ).all()
    by_type = db.execute(
        select(IssueType.name, IssueType.color, func.count(Issue.id))
        .join(Issue, (Issue.type_id == IssueType.id) & (Issue.project_id == project.id), isouter=True)
        .where(IssueType.project_id == project.id)
        .group_by(IssueType.id)
        .order_by(IssueType.position)
    ).all()
    by_priority = db.execute(
        select(IssuePriority.name, IssuePriority.color, IssuePriority.level, func.count(Issue.id))
        .join(Issue, (Issue.priority_id == IssuePriority.id) & base[0] & base[1], isouter=True)
        .where(IssuePriority.organization_id == project.organization_id)
        .group_by(IssuePriority.id)
        .order_by(IssuePriority.level.desc())
    ).all()
    return {
        "status": [{"name": n, "color": c, "category": cat.value, "count": k} for _, n, c, cat, k in by_status],
        "type": [{"name": n, "color": c, "count": k} for n, c, k in by_type],
        "priority": [{"name": n, "color": c, "level": lv, "count": k} for n, c, lv, k in by_priority],
    }


def workload(db: Session, project_ids: list[uuid.UUID]) -> list[dict]:
    if not project_ids:
        return []
    rows = db.execute(
        select(
            User.id,
            User.full_name,
            User.avatar_color,
            func.count(Issue.id).filter(IssueStatus.category != StatusCategory.done),
            func.coalesce(func.sum(Issue.story_points).filter(IssueStatus.category != StatusCategory.done), 0),
            func.count(Issue.id).filter(IssueStatus.category == StatusCategory.in_progress),
            func.count(Issue.id).filter(IssueStatus.category == StatusCategory.done),
        )
        .join(Issue, Issue.assignee_id == User.id)
        .join(IssueStatus, IssueStatus.id == Issue.status_id)
        .where(Issue.project_id.in_(project_ids))
        .group_by(User.id)
    ).all()
    out = [
        {
            "user_id": str(uid),
            "name": name,
            "avatar_color": color,
            "open": o,
            "open_points": float(p),
            "in_progress": ip,
            "done": d,
        }
        for uid, name, color, o, p, ip, d in rows
    ]
    return sorted(out, key=lambda r: (-r["open_points"], -r["open"]))


def trend(db: Session, access: Access, project_ids: list[uuid.UUID], days: int = 30) -> list[dict]:
    today = datetime.now(UTC).date()
    start = today - timedelta(days=days - 1)
    if not project_ids:
        return [
            {"date": (start + timedelta(days=i)).isoformat(), "created": 0, "resolved": 0, "open": 0}
            for i in range(days)
        ]
    created = dict(
        db.execute(
            select(func.date(Issue.created_at), func.count())
            .where(Issue.project_id.in_(project_ids), func.date(Issue.created_at) >= start)
            .group_by(func.date(Issue.created_at))
        ).all()
    )
    resolved = dict(
        db.execute(
            select(func.date(Issue.resolved_at), func.count())
            .where(Issue.project_id.in_(project_ids), func.date(Issue.resolved_at) >= start)
            .group_by(func.date(Issue.resolved_at))
        ).all()
    )
    open_before = (
        db.scalar(
            select(func.count()).where(
                Issue.project_id.in_(project_ids),
                func.date(Issue.created_at) < start,
                (Issue.resolved_at.is_(None)) | (func.date(Issue.resolved_at) >= start),
            )
        )
        or 0
    )
    out, running = [], open_before
    for i in range(days):
        d = start + timedelta(days=i)
        c, r = created.get(d, 0), resolved.get(d, 0)
        running += c - r
        out.append({"date": d.isoformat(), "created": c, "resolved": r, "open": running})
    return out


# ---------------------------------------------------------------------------- health


@dataclass
class HealthAssessment:
    suggested: ProjectHealth
    score: int
    signals: list[dict] = field(default_factory=list)


def assess_health(db: Session, project: Project) -> HealthAssessment:
    """Transparent, rule-based assessment. Each signal explains itself."""
    today = datetime.now(UTC).date()
    prog = progress_for(db, [project.id])[project.id]
    signals: list[dict] = []
    score = 100

    if project.start_date and project.target_date and project.target_date > project.start_date:
        elapsed = min(
            1.0, max(0.0, (today - project.start_date).days / (project.target_date - project.start_date).days)
        )
        gap = elapsed * 100 - prog.percent
        if today > project.target_date and prog.percent < 100:
            score -= 40
            signals.append(
                {
                    "level": "bad",
                    "title": "Past target date",
                    "detail": f"Target was {project.target_date.isoformat()}; {prog.percent:.0f}% complete.",
                }
            )
        elif gap > 25:
            score -= 25
            signals.append(
                {
                    "level": "bad",
                    "title": "Behind schedule",
                    "detail": f"{elapsed * 100:.0f}% of the timeline has elapsed but only {prog.percent:.0f}% of the work is done.",
                }
            )
        elif gap > 10:
            score -= 10
            signals.append(
                {
                    "level": "warn",
                    "title": "Slightly behind schedule",
                    "detail": f"{elapsed * 100:.0f}% of time elapsed vs {prog.percent:.0f}% done.",
                }
            )
        else:
            signals.append(
                {
                    "level": "good",
                    "title": "On schedule",
                    "detail": f"{prog.percent:.0f}% done with {elapsed * 100:.0f}% of the timeline elapsed.",
                }
            )

    open_ids = select(IssueStatus.id).where(
        IssueStatus.workflow_id == project.workflow_id, IssueStatus.category != StatusCategory.done
    )
    overdue = (
        db.scalar(
            select(func.count()).where(
                Issue.project_id == project.id,
                Issue.status_id.in_(open_ids),
                _non_epic(project.id),
                Issue.due_date < today,
            )
        )
        or 0
    )
    open_count = max(1, prog.total - prog.done)
    if overdue:
        ratio = overdue / open_count
        penalty = 20 if ratio > 0.15 else 10
        score -= penalty
        signals.append(
            {
                "level": "bad" if penalty == 20 else "warn",
                "title": f"{overdue} overdue issue(s)",
                "detail": f"{ratio * 100:.0f}% of open work is past its due date.",
            }
        )

    urgent_unassigned = (
        db.scalar(
            select(func.count()).where(
                Issue.project_id == project.id,
                Issue.status_id.in_(open_ids),
                Issue.assignee_id.is_(None),
                _non_epic(project.id),
                Issue.priority_id.in_(select(IssuePriority.id).where(IssuePriority.level >= 3)),
            )
        )
        or 0
    )
    if urgent_unassigned:
        score -= 10
        signals.append(
            {
                "level": "warn",
                "title": f"{urgent_unassigned} high-priority issue(s) unassigned",
                "detail": "Urgent/high work without an owner tends to stall.",
            }
        )

    sprint = db.scalar(select(Sprint).where(Sprint.project_id == project.id, Sprint.state == SprintState.active))
    if sprint and sprint.start_date and sprint.end_date and sprint.end_date > sprint.start_date:
        st = db.execute(
            select(
                func.coalesce(func.sum(Issue.story_points), 0),
                func.coalesce(func.sum(Issue.story_points).filter(IssueStatus.category == StatusCategory.done), 0),
            )
            .join(IssueStatus, IssueStatus.id == Issue.status_id)
            .where(Issue.sprint_id == sprint.id)
        ).one()
        total, done = float(st[0]), float(st[1])
        t_frac = min(1.0, max(0.0, (today - sprint.start_date).days / (sprint.end_date - sprint.start_date).days))
        w_frac = done / total if total else 0
        if total and t_frac - w_frac > 0.3:
            score -= 15
            signals.append(
                {
                    "level": "warn",
                    "title": f"{sprint.name} is burning down slowly",
                    "detail": f"{t_frac * 100:.0f}% of the sprint has elapsed, {w_frac * 100:.0f}% of points are done.",
                }
            )
        elif total:
            signals.append(
                {
                    "level": "good",
                    "title": f"{sprint.name} on pace",
                    "detail": f"{w_frac * 100:.0f}% of points done, {t_frac * 100:.0f}% of time elapsed.",
                }
            )

    vel = [
        float(s.completed_points or 0) / float(s.committed_points)
        for s in db.scalars(
            select(Sprint)
            .where(Sprint.project_id == project.id, Sprint.state == SprintState.completed, Sprint.committed_points > 0)
            .order_by(Sprint.completed_at.desc())
            .limit(3)
        )
    ]
    if vel:
        avg = sum(vel) / len(vel)
        if avg < 0.7:
            score -= 10
            signals.append(
                {
                    "level": "warn",
                    "title": "Sprint commitments often missed",
                    "detail": f"Recent sprints delivered {avg * 100:.0f}% of committed points on average.",
                }
            )
        else:
            signals.append(
                {
                    "level": "good",
                    "title": "Reliable delivery",
                    "detail": f"Recent sprints delivered {avg * 100:.0f}% of committed points.",
                }
            )

    score = max(0, score)
    suggested = (
        ProjectHealth.on_track if score >= 75 else ProjectHealth.at_risk if score >= 50 else ProjectHealth.off_track
    )
    return HealthAssessment(suggested, score, signals)


def project_overview(db: Session, access: Access, project_id: uuid.UUID) -> dict:
    project = access.require_project(project_id)
    today = datetime.now(UTC).date()
    prog = progress_for(db, [project.id])[project.id]
    open_ids = select(IssueStatus.id).where(
        IssueStatus.workflow_id == project.workflow_id, IssueStatus.category != StatusCategory.done
    )
    overdue = (
        db.scalar(
            select(func.count()).where(
                Issue.project_id == project.id, Issue.status_id.in_(open_ids), Issue.due_date < today
            )
        )
        or 0
    )
    unassigned = (
        db.scalar(
            select(func.count()).where(
                Issue.project_id == project.id,
                Issue.status_id.in_(open_ids),
                Issue.assignee_id.is_(None),
                _non_epic(project.id),
            )
        )
        or 0
    )
    health = assess_health(db, project)
    return {
        "progress": {**prog.__dict__, "percent": prog.percent},
        "overdue": overdue,
        "unassigned_open": unassigned,
        "distribution": _distribution(db, project),
        "workload": workload(db, [project.id]),
        "health": {
            "current": project.health.value,
            "suggested": health.suggested.value,
            "score": health.score,
            "signals": health.signals,
        },
    }


def workspace_overview(db: Session, access: Access, workspace_id: uuid.UUID) -> dict:
    access.require_workspace(workspace_id)
    project_ids = access.readable_project_ids(workspace_id)
    projects = list(db.scalars(select(Project).where(Project.id.in_(project_ids or [uuid.uuid4()]))))
    prog = progress_for(db, project_ids)
    today = datetime.now(UTC).date()
    open_q = Issue.status_id.in_(select(IssueStatus.id).where(IssueStatus.category != StatusCategory.done))
    my_open = (
        db.scalar(
            select(func.count()).where(
                Issue.project_id.in_(project_ids or [uuid.uuid4()]), Issue.assignee_id == access.actor.id, open_q
            )
        )
        or 0
    )
    my_overdue = (
        db.scalar(
            select(func.count()).where(
                Issue.project_id.in_(project_ids or [uuid.uuid4()]),
                Issue.assignee_id == access.actor.id,
                open_q,
                Issue.due_date < today,
            )
        )
        or 0
    )
    return {
        "projects": [
            {
                "id": str(p.id),
                "key": p.key,
                "name": p.name,
                "color": p.color,
                "health": p.health.value,
                "status": p.status.value,
                "percent": prog[p.id].percent,
                "total": prog[p.id].total,
                "done": prog[p.id].done,
                "target_date": p.target_date.isoformat() if p.target_date else None,
            }
            for p in projects
        ],
        "totals": {
            "issues": sum(p.total for p in prog.values()),
            "done": sum(p.done for p in prog.values()),
            "in_progress": sum(p.in_progress for p in prog.values()),
        },
        "my_open": my_open,
        "my_overdue": my_overdue,
        "workload": workload(db, project_ids),
        "trend": trend(db, access, project_ids, 30),
    }
