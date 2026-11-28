import uuid
from datetime import date

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel, Field

from app.api.deps import DB, AccessDep
from app.models.enums import GoalStatus
from app.schemas.common import ORM, UserBrief
from app.services import analytics, goals

router = APIRouter(tags=["reports"])


@router.get("/projects/{project_id}/analytics/overview")
def project_overview(project_id: uuid.UUID, db: DB, access: AccessDep):
    return analytics.project_overview(db, access, project_id)


@router.get("/projects/{project_id}/analytics/velocity")
def project_velocity(project_id: uuid.UUID, db: DB, access: AccessDep):
    return analytics.velocity(db, access, project_id)


@router.get("/projects/{project_id}/analytics/trend")
def project_trend(project_id: uuid.UUID, db: DB, access: AccessDep, days: int = Query(default=30, ge=7, le=180)):
    access.require_project(project_id)
    return analytics.trend(db, access, [project_id], days)


@router.get("/sprints/{sprint_id}/burndown")
def sprint_burndown(sprint_id: uuid.UUID, db: DB, access: AccessDep):
    return analytics.burndown(db, access, sprint_id)


@router.get("/workspaces/{workspace_id}/analytics/overview")
def workspace_overview(workspace_id: uuid.UUID, db: DB, access: AccessDep):
    return analytics.workspace_overview(db, access, workspace_id)


# ---------------------------------------------------------------- goals


class GoalIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    status: GoalStatus = GoalStatus.planned
    target_date: date | None = None
    owner_id: uuid.UUID | None = None
    project_ids: list[uuid.UUID] = Field(default_factory=list, max_length=50)


class GoalUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    status: GoalStatus | None = None
    target_date: date | None = None
    owner_id: uuid.UUID | None = None
    project_ids: list[uuid.UUID] | None = Field(default=None, max_length=50)


class GoalBase(ORM):
    id: uuid.UUID
    title: str
    description: str | None
    status: GoalStatus
    target_date: date | None
    owner: UserBrief | None


class GoalOut(BaseModel):
    goal: GoalBase
    progress: float
    projects: list[dict]


@router.get("/workspaces/{workspace_id}/goals", response_model=list[GoalOut])
def list_goals(workspace_id: uuid.UUID, db: DB, access: AccessDep):
    return goals.list_goals(db, access, workspace_id)


@router.post("/workspaces/{workspace_id}/goals", response_model=GoalBase, status_code=201)
def create_goal(workspace_id: uuid.UUID, body: GoalIn, db: DB, access: AccessDep):
    return goals.create_goal(db, access, workspace_id, body.model_dump())


@router.patch("/goals/{goal_id}", response_model=GoalBase)
def update_goal(goal_id: uuid.UUID, body: GoalUpdate, db: DB, access: AccessDep):
    return goals.update_goal(db, access, goal_id, body.model_dump(exclude_unset=True))


@router.delete("/goals/{goal_id}", status_code=204)
def delete_goal(goal_id: uuid.UUID, db: DB, access: AccessDep):
    goals.delete_goal(db, access, goal_id)
    return Response(status_code=204)
