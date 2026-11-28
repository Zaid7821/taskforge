import json
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Query, Response
from sqlalchemy import and_, or_, select

from app.api.deps import DB, AccessDep
from app.core.errors import ValidationFailed
from app.models import Issue, IssueAttachment, IssueStatus, IssueType, IssueWatcher, Project, Sprint, User
from app.models.enums import IssueKind, ProjectTemplate, SprintState, StatusCategory
from app.schemas.common import Page, UserBrief
from app.schemas.issues import (
    ActivityOut,
    AttachmentOut,
    BoardColumn,
    BoardOut,
    BulkUpdateIn,
    IssueCreate,
    IssueDetail,
    IssueMove,
    IssueRef,
    IssueSearchIn,
    IssueSummary,
    IssueUpdate,
    SprintBrief,
    StatusOut,
)
from app.services import issues as svc
from app.services.access import Access
from app.services.filters import compile_filter
from app.services.workflow_rules import allowed_target_ids

router = APIRouter(tags=["issues"])

BOARD_LIMIT = 500


def summaries(db, issues: list[Issue]) -> list[IssueSummary]:
    counts = svc.counts_for(db, [i.id for i in issues])
    return [IssueSummary.model_validate(i).model_copy(update=counts[i.id]) for i in issues]


def detail(db, access: Access, issue: Issue) -> IssueDetail:
    project = db.get(Project, issue.project_id)
    children = db.scalars(select(Issue).where(Issue.parent_id == issue.id).order_by(Issue.rank)).unique().all()
    parent = db.get(Issue, issue.parent_id) if issue.parent_id else None
    watchers = db.scalars(
        select(User).join(IssueWatcher, IssueWatcher.user_id == User.id).where(IssueWatcher.issue_id == issue.id)
    ).all()
    attachments = db.scalars(
        select(IssueAttachment).where(IssueAttachment.issue_id == issue.id).order_by(IssueAttachment.created_at)
    ).all()
    role = access.project_role(project)
    base = summaries(db, [issue])[0].model_dump()
    return IssueDetail(
        **base,
        description=issue.description,
        reporter=UserBrief.model_validate(issue.reporter) if issue.reporter else None,
        parent=IssueRef.model_validate(parent) if parent else None,
        children=summaries(db, list(children)),
        watchers=[UserBrief.model_validate(w) for w in watchers],
        watching=any(w.id == access.actor.id for w in watchers),
        attachments=[AttachmentOut.model_validate(a) for a in attachments],
        allowed_status_ids=sorted(allowed_target_ids(db, project, issue, role), key=str) if role else [],
        project_key=project.key,
    )


def _parse_filter(raw: str | None) -> dict | None:
    if not raw:
        return None
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValidationFailed("filter must be JSON", code="invalid_filter") from exc
    if not isinstance(value, dict):
        raise ValidationFailed("filter must be an object", code="invalid_filter")
    return value


# ---------------------------------------------------------------- CRUD


@router.post("/projects/{project_id}/issues", response_model=IssueDetail, status_code=201)
def create_issue(project_id: uuid.UUID, body: IssueCreate, db: DB, access: AccessDep):
    issue = svc.create_issue(db, access, project_id, body.model_dump())
    return detail(db, access, issue)


@router.post("/projects/{project_id}/issues/search", response_model=Page[IssueSummary])
def search_project_issues(project_id: uuid.UUID, body: IssueSearchIn, db: DB, access: AccessDep):
    access.require_project(project_id)
    items, total = svc.search(
        db, access, project_ids=[project_id], filter_=body.filter, sort=body.sort, limit=body.limit, offset=body.offset
    )
    return Page(items=summaries(db, items), total=total, limit=body.limit, offset=body.offset)


@router.post("/workspaces/{workspace_id}/issues/search", response_model=Page[IssueSummary])
def search_workspace_issues(workspace_id: uuid.UUID, body: IssueSearchIn, db: DB, access: AccessDep):
    access.require_workspace(workspace_id)
    ids = access.readable_project_ids(workspace_id)
    items, total = svc.search(
        db, access, project_ids=ids, filter_=body.filter, sort=body.sort, limit=body.limit, offset=body.offset
    )
    return Page(items=summaries(db, items), total=total, limit=body.limit, offset=body.offset)


@router.get("/issues/{issue_id}", response_model=IssueDetail)
def get_issue(issue_id: uuid.UUID, db: DB, access: AccessDep):
    issue, _ = access.require_issue(issue_id)
    return detail(db, access, issue)


@router.get("/orgs/{org_id}/issues/by-key/{key}", response_model=IssueDetail)
def get_issue_by_key(org_id: uuid.UUID, key: str, db: DB, access: AccessDep):
    return detail(db, access, svc.get_by_key(db, access, org_id, key))


@router.patch("/issues/{issue_id}", response_model=IssueDetail)
def update_issue(issue_id: uuid.UUID, body: IssueUpdate, db: DB, access: AccessDep):
    issue = svc.update_issue(db, access, issue_id, body.model_dump(exclude_unset=True))
    return detail(db, access, issue)


@router.post("/issues/bulk-update", response_model=list[IssueSummary])
def bulk_update(body: BulkUpdateIn, db: DB, access: AccessDep):
    issues = svc.bulk_update(db, access, body.issue_ids, body.changes.model_dump(exclude_unset=True))
    return summaries(db, issues)


@router.post("/issues/{issue_id}/move", response_model=IssueSummary)
def move_issue(issue_id: uuid.UUID, body: IssueMove, db: DB, access: AccessDep):
    issue = svc.move_issue(db, access, issue_id, **body.model_dump())
    return summaries(db, [issue])[0]


@router.delete("/issues/{issue_id}", status_code=204)
def delete_issue(issue_id: uuid.UUID, db: DB, access: AccessDep):
    svc.delete_issue(db, access, issue_id)
    return Response(status_code=204)


@router.get("/issues/{issue_id}/activity", response_model=list[ActivityOut])
def issue_activity(issue_id: uuid.UUID, db: DB, access: AccessDep):
    return svc.activity(db, access, issue_id)


@router.post("/issues/{issue_id}/watch", status_code=204)
def watch(issue_id: uuid.UUID, db: DB, access: AccessDep):
    svc.set_watching(db, access, issue_id, True)
    return Response(status_code=204)


@router.delete("/issues/{issue_id}/watch", status_code=204)
def unwatch(issue_id: uuid.UUID, db: DB, access: AccessDep):
    svc.set_watching(db, access, issue_id, False)
    return Response(status_code=204)


# ---------------------------------------------------------------- board


@router.get("/projects/{project_id}/board", response_model=BoardOut)
def board(project_id: uuid.UUID, db: DB, access: AccessDep, filter: str | None = Query(default=None)):
    """Kanban: all non-epic issues (done ones only if resolved in the last 14 days).
    Scrum: issues in the active sprint."""
    project = access.require_project(project_id)
    statuses = db.scalars(
        select(IssueStatus).where(IssueStatus.workflow_id == project.workflow_id).order_by(IssueStatus.position)
    ).all()
    epic_types = select(IssueType.id).where(IssueType.project_id == project.id, IssueType.kind == IssueKind.epic)
    where = [
        Issue.project_id == project.id,
        Issue.type_id.not_in(epic_types),
        compile_filter(_parse_filter(filter), access.actor.id),
    ]
    sprint = None
    if project.template == ProjectTemplate.scrum:
        sprint = db.scalar(select(Sprint).where(Sprint.project_id == project.id, Sprint.state == SprintState.active))
        if sprint is None:
            return BoardOut(
                columns=[BoardColumn(status=StatusOut.model_validate(s), issues=[]) for s in statuses],
                sprint=None,
                truncated=False,
            )
        where.append(Issue.sprint_id == sprint.id)
    else:
        done_ids = [s.id for s in statuses if s.category == StatusCategory.done]
        cutoff = datetime.now(UTC) - timedelta(days=14)
        where.append(
            or_(Issue.status_id.not_in(done_ids), and_(Issue.resolved_at.is_not(None), Issue.resolved_at >= cutoff))
        )
    issues = (
        db.scalars(select(Issue).where(*where).order_by(Issue.rank, Issue.number).limit(BOARD_LIMIT + 1)).unique().all()
    )
    truncated = len(issues) > BOARD_LIMIT
    items = summaries(db, list(issues[:BOARD_LIMIT]))
    by_status: dict = {s.id: [] for s in statuses}
    for it in items:
        by_status.setdefault(it.status_id, []).append(it)
    return BoardOut(
        columns=[BoardColumn(status=StatusOut.model_validate(s), issues=by_status[s.id]) for s in statuses],
        sprint=SprintBrief.model_validate(sprint) if sprint else None,
        truncated=truncated,
    )
