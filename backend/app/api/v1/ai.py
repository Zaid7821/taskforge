import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.api.deps import DB, AccessDep
from app.core import ratelimit
from app.core.config import get_settings
from app.services.ai import service as ai
from app.services.ai.provider import get_provider

router = APIRouter(prefix="/ai", tags=["ai"])


class PromptIn(BaseModel):
    prompt: str = Field(min_length=5, max_length=4000)


class GuidanceIn(BaseModel):
    guidance: str = Field(default="", max_length=2000)


class ApplyIn(BaseModel):
    payload: dict[str, Any] | None = Field(default=None, description="Optionally edited payload; validated again")
    sprint_id: uuid.UUID | None = None


class ProposalOut(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    kind: str
    status: str
    prompt: str
    payload: dict[str, Any]
    result: dict[str, Any] | None
    source_issue_id: uuid.UUID | None
    model: str
    created_at: datetime
    decided_at: datetime | None

    model_config = {"from_attributes": True}


def _limit_narrative(access) -> None:
    if get_provider() is not None:
        ratelimit.hit("ai", str(access.actor.id), limit=get_settings().ai_rate_limit_per_minute, window_seconds=60)


@router.get("/status")
def ai_status():
    return ai.status()


@router.post("/projects/{project_id}/generate-tasks", response_model=ProposalOut, status_code=201)
def generate_tasks(project_id: uuid.UUID, body: PromptIn, db: DB, access: AccessDep):
    return ai.generate_tasks(db, access, project_id, body.prompt)


@router.post("/issues/{issue_id}/breakdown", response_model=ProposalOut, status_code=201)
def breakdown(issue_id: uuid.UUID, body: GuidanceIn, db: DB, access: AccessDep):
    return ai.breakdown_epic(db, access, issue_id, body.guidance)


@router.post("/issues/{issue_id}/acceptance-criteria", response_model=ProposalOut, status_code=201)
def acceptance_criteria(issue_id: uuid.UUID, db: DB, access: AccessDep):
    return ai.acceptance_criteria(db, access, issue_id)


@router.get("/projects/{project_id}/proposals", response_model=list[ProposalOut])
def list_proposals(project_id: uuid.UUID, db: DB, access: AccessDep):
    return ai.list_proposals(db, access, project_id)


@router.post("/proposals/{proposal_id}/apply", response_model=ProposalOut)
def apply_proposal(proposal_id: uuid.UUID, body: ApplyIn, db: DB, access: AccessDep):
    return ai.apply_proposal(db, access, proposal_id, body.payload, body.sprint_id)


@router.post("/proposals/{proposal_id}/reject", response_model=ProposalOut)
def reject_proposal(proposal_id: uuid.UUID, db: DB, access: AccessDep):
    return ai.reject_proposal(db, access, proposal_id)


@router.post("/issues/{issue_id}/summarize")
def summarize(issue_id: uuid.UUID, db: DB, access: AccessDep):
    return ai.summarize_discussion(db, access, issue_id)


@router.get("/projects/{project_id}/sprint-summary")
def sprint_summary(project_id: uuid.UUID, db: DB, access: AccessDep, sprint_id: uuid.UUID | None = None):
    _limit_narrative(access)
    return ai.sprint_summary(db, access, project_id, sprint_id)


@router.get("/projects/{project_id}/overdue")
def overdue(project_id: uuid.UUID, db: DB, access: AccessDep):
    return ai.overdue_work(db, access, project_id)


@router.get("/projects/{project_id}/health")
def health(project_id: uuid.UUID, db: DB, access: AccessDep):
    _limit_narrative(access)
    return ai.explain_health(db, access, project_id)


@router.get("/projects/{project_id}/prioritize")
def prioritize(project_id: uuid.UUID, db: DB, access: AccessDep):
    _limit_narrative(access)
    return ai.prioritize(db, access, project_id)


@router.get("/sprints/{sprint_id}/retrospective")
def retrospective(sprint_id: uuid.UUID, db: DB, access: AccessDep):
    _limit_narrative(access)
    return ai.retrospective(db, access, sprint_id)
