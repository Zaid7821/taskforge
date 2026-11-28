"""Realistic sample project, created through the normal service layer.

Everything is written by the same services the API uses (so permissions, workflow and
key allocation rules apply). Afterwards, timestamps are shifted into the past so that
sprint history, burndown and velocity charts have real recorded data to show.
"""

import random
import uuid
from datetime import UTC, datetime, time, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import (
    Issue,
    IssueActivity,
    IssueComment,
    IssueLabel,
    IssuePriority,
    IssueStatus,
    IssueType,
    Project,
    Sprint,
    SprintIssue,
    User,
    WorkspaceMember,
)
from app.models.enums import ProjectHealth, ProjectTemplate
from app.services import issues as issue_svc
from app.services import projects as project_svc
from app.services import sprints as sprint_svc
from app.services.access import Access

EPICS = [
    (
        "Authentication & onboarding",
        "Let new users sign up, sign in with Google and get to value in under two minutes.",
    ),
    ("Offline sync", "Edits made without connectivity sync reliably when the device comes back online."),
    ("Payments", "Subscriptions with card and wallet payments, invoices and dunning."),
    ("Performance & quality", "Cold start under 1.5s on mid-range Android, crash-free sessions above 99.8%."),
]

# (epic index, kind, summary, points, priority level, labels)
ITEMS = [
    (0, "story", "Email + password sign up with verification", 5, 3, ["backend", "frontend"]),
    (0, "story", "Sign in with Google", 5, 3, ["backend"]),
    (0, "task", "OAuth callback endpoint and token exchange", 3, 3, ["backend"]),
    (0, "task", "Login screen UI polish", 2, 2, ["frontend", "design"]),
    (0, "bug", "Password reset link expires immediately on iOS Mail", 2, 4, ["customer", "backend"]),
    (0, "story", "Guided first-run checklist", 3, 2, ["frontend", "design"]),
    (0, "task", "Automated tests for auth flows", 3, 2, ["backend"]),
    (1, "story", "Queue local edits while offline", 8, 3, ["frontend"]),
    (1, "story", "Conflict resolution for concurrent edits", 8, 3, ["backend"]),
    (1, "task", "Sync status indicator in the header", 2, 1, ["frontend", "design"]),
    (1, "bug", "Duplicate items created after reconnect", 3, 4, ["backend", "customer"]),
    (1, "task", "Background sync scheduler on Android", 5, 2, ["frontend"]),
    (2, "story", "Subscription checkout with cards", 8, 3, ["backend", "frontend"]),
    (2, "story", "Apple Pay and Google Pay", 5, 2, ["frontend"]),
    (2, "task", "Webhook handler for payment events", 3, 3, ["backend"]),
    (2, "story", "Downloadable invoices", 3, 1, ["backend"]),
    (2, "bug", "Currency shown as USD for EU customers", 2, 3, ["customer"]),
    (3, "task", "Lazy-load the analytics SDK", 2, 2, ["frontend", "tech-debt"]),
    (3, "task", "Image cache with size limits", 3, 2, ["frontend"]),
    (3, "bug", "Crash when rotating device on settings screen", 3, 4, ["frontend", "customer"]),
    (3, "task", "Remove deprecated networking layer", 5, 1, ["tech-debt"]),
    (3, "story", "Performance dashboard for releases", 3, 1, ["infra"]),
    (None, "task", "Set up error monitoring alerts", 2, 2, ["infra"]),
    (None, "bug", "Typo in welcome email subject", 1, 1, ["customer"]),
    (None, "task", "Upgrade CI runners to the latest image", 2, 1, ["infra", "tech-debt"]),
    (None, "story", "Dark mode for settings screens", 3, 1, ["design", "frontend"]),
]

DESCRIPTION = """## Context
{context}

## Acceptance criteria
- [ ] Behaviour matches the design spec on iOS and Android
- [ ] Analytics event is recorded for success and failure
- [ ] Covered by automated tests
"""

COMMENTS = [
    "I looked into this — the root cause is in the token refresh path. Draft PR coming today.",
    "Design is signed off. Spacing tokens are in the Figma library.",
    "Can we split this? The API part is ready but the UI needs another pass.",
    "QA verified on Pixel 7 and iPhone 14, looks good 👍",
]


def _at(day, hour=10) -> datetime:
    return datetime.combine(day, time(hour, random.randint(0, 59)), tzinfo=UTC)


def _unique_key(db: Session, org_id: uuid.UUID, base: str = "ATLAS") -> str:
    key, n = base, 1
    while db.scalar(select(Project.id).where(Project.organization_id == org_id, Project.key == key)):
        n += 1
        key = f"{base[:8]}{n}"
    return key


def create_sample_project(db: Session, access: Access, workspace_id: uuid.UUID, seed: int = 7) -> Project:
    random.seed(seed)
    ws = access.require_workspace(workspace_id)
    today = datetime.now(UTC).date()
    project = project_svc.create_project(
        db,
        access,
        workspace_id,
        name="Atlas Mobile App",
        key=_unique_key(db, ws.organization_id),
        template=ProjectTemplate.scrum,
        description="Sample project: the next major release of our mobile app. Explore the board, backlog, "
        "sprints and reports — everything here is editable.",
        start_date=today - timedelta(days=50),
        target_date=today + timedelta(days=40),
        icon="smartphone",
        color="#0ea5e9",
    )
    members = list(
        db.scalars(
            select(User)
            .join(WorkspaceMember, WorkspaceMember.user_id == User.id)
            .where(WorkspaceMember.workspace_id == ws.id)
        ).all()
    ) or [access.actor.user]
    types = {t.kind.value: t for t in db.scalars(select(IssueType).where(IssueType.project_id == project.id))}
    prios = {
        p.level: p for p in db.scalars(select(IssuePriority).where(IssuePriority.organization_id == ws.organization_id))
    }
    labels = {lbl.name: lbl for lbl in db.scalars(select(IssueLabel).where(IssueLabel.workspace_id == ws.id))}
    statuses = list(
        db.scalars(
            select(IssueStatus).where(IssueStatus.workflow_id == project.workflow_id).order_by(IssueStatus.position)
        )
    )
    by_name = {s.name: s for s in statuses}
    done = by_name["Done"]

    epics = []
    for title, ctx in EPICS:
        epics.append(
            issue_svc.create_issue(
                db,
                access,
                project.id,
                {
                    "summary": title,
                    "description": f"## Goal\n{ctx}",
                    "type_id": types["epic"].id,
                    "priority_id": prios[3].id,
                },
            )
        )

    issues = []
    for i, (epic_idx, kind, summary, pts, level, lbls) in enumerate(ITEMS):
        assignee = members[i % len(members)]
        issues.append(
            issue_svc.create_issue(
                db,
                access,
                project.id,
                {
                    "summary": summary,
                    "description": DESCRIPTION.format(
                        context=f"Part of the {EPICS[epic_idx][0] if epic_idx is not None else 'platform'} work."
                    ),
                    "type_id": types[kind].id,
                    "priority_id": prios[level].id,
                    "assignee_id": assignee.id,
                    "parent_id": epics[epic_idx].id if epic_idx is not None else None,
                    "story_points": pts,
                    "label_ids": [labels[n].id for n in lbls if n in labels],
                },
            )
        )

    # Sprint plan: three completed (two weeks each), one active, one planned.
    plan = [issues[0:6], issues[6:12], issues[12:17], issues[17:23], issues[23:26]]
    sprint_starts = [
        today - timedelta(days=47),
        today - timedelta(days=33),
        today - timedelta(days=19),
        today - timedelta(days=5),
    ]
    goals = [
        "Users can create accounts and sign in",
        "Offline edits never get lost",
        "Customers can subscribe and pay",
        "Ship a fast, stable release candidate",
        "Polish and launch prep",
    ]
    sprints: list[Sprint] = []
    for n, chunk in enumerate(plan):
        sp = sprint_svc.create_sprint(db, access, project.id, name=None, goal=goals[n], start_date=None, end_date=None)
        sprints.append(sp)
        for issue in chunk:
            issue_svc.update_issue(db, access, issue.id, {"sprint_id": sp.id})

    timeline: dict[uuid.UUID, list[tuple[datetime, str]]] = {}  # issue -> [(when, status name)]
    for n in range(3):  # completed sprints
        sp, start = sprints[n], sprint_starts[n]
        sprint_svc.start_sprint(db, access, sp.id, start_date=start, end_date=start + timedelta(days=13), goal=None)
        chunk = plan[n]
        finished = chunk[:-1] if n < 2 else chunk[:-2]  # some carry-over for realism
        for k, issue in enumerate(finished):
            day = start + timedelta(days=2 + (k * 11) // max(1, len(finished)))
            issue_svc.update_issue(db, access, issue.id, {"status_id": by_name["In Progress"].id})
            issue_svc.update_issue(db, access, issue.id, {"status_id": done.id})
            timeline[issue.id] = [(_at(day - timedelta(days=2)), "In Progress"), (_at(day, 16), "Done")]
        target = sprints[n + 1]
        sprint_svc.complete_sprint(db, access, sp.id, target.id)
        sp.started_at = _at(start, 9)
        sp.completed_at = _at(start + timedelta(days=13), 17)

    # Active sprint, started five days ago.
    active, start = sprints[3], sprint_starts[3]
    sprint_svc.start_sprint(db, access, active.id, start_date=start, end_date=start + timedelta(days=13), goal=None)
    active.started_at = _at(start, 9)
    active_issues = list(db.scalars(select(Issue).where(Issue.sprint_id == active.id)).unique())
    for k, issue in enumerate(active_issues):
        if k < 3:
            issue_svc.update_issue(db, access, issue.id, {"status_id": by_name["In Progress"].id})
            issue_svc.update_issue(db, access, issue.id, {"status_id": done.id})
            day = start + timedelta(days=1 + k)
            timeline[issue.id] = [(_at(day - timedelta(days=1)), "In Progress"), (_at(day, 15), "Done")]
        elif k < 6:
            issue_svc.update_issue(
                db, access, issue.id, {"status_id": by_name["In Progress" if k % 2 else "In Review"].id}
            )
            timeline[issue.id] = [(_at(start + timedelta(days=2)), "moved")]
    # One overdue item so "overdue work" has something to find.
    if len(active_issues) > 6:
        issue_svc.update_issue(db, access, active_issues[6].id, {"due_date": today - timedelta(days=2)})

    for k, issue in enumerate(issues[:4]):
        db.add(
            IssueComment(
                organization_id=project.organization_id,
                issue_id=issue.id,
                author_id=members[(k + 1) % len(members)].id,
                body=COMMENTS[k],
            )
        )

    db.flush()
    _backdate(db, project, sprints, sprint_starts, plan, timeline, today)
    project_svc.post_update(
        db,
        access,
        project.id,
        ProjectHealth.at_risk,
        "Payments slipped by a week because of the wallet provider review. Offline sync is done; "
        "the release candidate sprint is on track.",
    )
    return project


def _backdate(db, project, sprints, sprint_starts, plan, timeline, today) -> None:
    """Move creation/transition/membership timestamps into the past to form a coherent history."""
    created_base = _at(today - timedelta(days=52))
    # Capture each issue's status changes in insertion order before any timestamps move.
    status_acts = {
        issue_id: sorted(
            db.scalars(
                select(IssueActivity).where(IssueActivity.issue_id == issue_id, IssueActivity.field == "status")
            ),
            key=lambda a: a.created_at,
        )
        for issue_id in timeline
    }
    keep = [a.id for acts in status_acts.values() for a in acts]
    db.execute(
        update(Issue).where(Issue.project_id == project.id).values(created_at=created_base, updated_at=created_base)
    )
    db.execute(
        update(IssueActivity)
        .where(IssueActivity.project_id == project.id, IssueActivity.id.not_in(keep))
        .values(created_at=created_base)
    )
    for n, sp in enumerate(sprints[:4]):
        start = _at(sprint_starts[n], 9)
        db.execute(
            update(SprintIssue)
            .where(SprintIssue.sprint_id == sp.id, SprintIssue.added_after_start.is_(False))
            .values(added_at=start - timedelta(hours=2))
        )
        db.execute(
            update(SprintIssue)
            .where(SprintIssue.sprint_id == sp.id, SprintIssue.added_after_start.is_(True))
            .values(added_at=start)
        )
        if n < 3:
            end = _at(sprint_starts[n] + timedelta(days=13), 17)
            db.execute(
                update(SprintIssue)
                .where(SprintIssue.sprint_id == sp.id, SprintIssue.removed_at.is_not(None))
                .values(removed_at=end)
            )
    for issue_id, steps in timeline.items():
        acts = status_acts[issue_id]
        if len(steps) == 1:  # a single "moved" marker applies to every recorded change
            steps = steps * len(acts)
        for act, (when, _) in zip(acts, steps, strict=False):
            act.created_at = when
        if steps and steps[-1][1] == "Done":
            db.execute(
                update(Issue).where(Issue.id == issue_id).values(resolved_at=steps[-1][0], updated_at=steps[-1][0])
            )
        elif steps:
            db.execute(update(Issue).where(Issue.id == issue_id).values(updated_at=steps[-1][0]))
    # Sprint-assignment activity happened at planning time, before each sprint started.
    db.execute(
        update(IssueActivity)
        .where(IssueActivity.project_id == project.id, IssueActivity.field == "sprint")
        .values(created_at=created_base + timedelta(days=1))
    )
