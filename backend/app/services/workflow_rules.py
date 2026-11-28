"""Workflow transition validation — the single gate for every status change."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ValidationFailed
from app.models import Issue, IssueStatus, Project, Workflow, WorkflowTransition
from app.models.enums import ProjectRole, StatusCategory


def status_in_workflow(db: Session, project: Project, status_id) -> IssueStatus:
    status = db.get(IssueStatus, status_id)
    if status is None or status.workflow_id != project.workflow_id:
        raise ValidationFailed("Status does not belong to this project's workflow", code="invalid_status")
    return status


def allowed_target_ids(db: Session, project: Project, issue: Issue, role: ProjectRole) -> set:
    """Status ids the actor may move this issue to (ignoring conditions)."""
    workflow = db.get(Workflow, project.workflow_id)
    statuses = db.scalars(select(IssueStatus.id).where(IssueStatus.workflow_id == project.workflow_id)).all()
    if workflow is None or not workflow.enforce_transitions:
        return set(statuses) - {issue.status_id}
    result = set()
    for t in db.scalars(select(WorkflowTransition).where(WorkflowTransition.workflow_id == project.workflow_id)):
        if (t.from_status_id is None or t.from_status_id == issue.status_id) and role.value in t.allowed_roles:
            result.add(t.to_status_id)
    result.discard(issue.status_id)
    return result


def validate_transition(db: Session, project: Project, issue: Issue, to_status: IssueStatus, role: ProjectRole) -> None:
    if to_status.id == issue.status_id:
        return
    workflow = db.get(Workflow, project.workflow_id)
    if workflow is None or not workflow.enforce_transitions:
        return
    candidates = db.scalars(
        select(WorkflowTransition).where(
            WorkflowTransition.workflow_id == project.workflow_id,
            WorkflowTransition.to_status_id == to_status.id,
            (WorkflowTransition.from_status_id == issue.status_id) | WorkflowTransition.from_status_id.is_(None),
        )
    ).all()
    if not candidates:
        current = db.get(IssueStatus, issue.status_id)
        raise ValidationFailed(
            f"The workflow does not allow moving from “{current.name if current else '?'}” to “{to_status.name}”",
            code="transition_not_allowed",
        )
    failures: list[str] = []
    for t in candidates:
        reasons = []
        if role.value not in t.allowed_roles:
            reasons.append(f"your role ({role.value}) is not permitted")
        if t.require_assignee and issue.assignee_id is None:
            reasons.append("an assignee is required")
        if t.require_estimate and issue.story_points is None:
            reasons.append("a story point estimate is required")
        if t.require_subtasks_done:
            open_children = db.scalar(
                select(func.count())
                .select_from(Issue)
                .join(IssueStatus, IssueStatus.id == Issue.status_id)
                .where(Issue.parent_id == issue.id, IssueStatus.category != StatusCategory.done)
            )
            if open_children:
                reasons.append(f"{open_children} sub-issue(s) are not done")
        if not reasons:
            return
        failures.extend(reasons)
    raise ValidationFailed(
        f"Cannot move to “{to_status.name}”: " + "; ".join(dict.fromkeys(failures)),
        code="transition_conditions_failed",
    )
