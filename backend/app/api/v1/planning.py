import uuid

from fastapi import APIRouter, Query, Response

from app.api.deps import DB, AccessDep
from app.api.v1.issues import summaries
from app.models import Sprint
from app.schemas.issues import StatusOut, TransitionOut, TypeOut, WorkflowOut
from app.schemas.planning import (
    BacklogOut,
    BacklogSprint,
    EnforcementIn,
    SprintComplete,
    SprintCompleteOut,
    SprintCreate,
    SprintOut,
    SprintReportOut,
    SprintStart,
    SprintUpdate,
    StatusCreate,
    StatusOrder,
    StatusUpdate,
    TransitionCreate,
    TransitionUpdate,
    TypeCreate,
    TypeUpdate,
)
from app.services import sprints as svc
from app.services import workflows as wf

router = APIRouter(tags=["planning"])


def sprint_out(db, sprint: Sprint, stats=None) -> SprintOut:
    st = stats or svc.sprint_stats(db, [sprint.id])[sprint.id]
    base = {f: getattr(sprint, f) for f in SprintOut.model_fields if hasattr(sprint, f)}
    return SprintOut(**{**base, **st})


@router.get("/projects/{project_id}/sprints", response_model=list[SprintOut])
def list_sprints(project_id: uuid.UUID, db: DB, access: AccessDep, include_completed: bool = True):
    sprints = svc.list_sprints(db, access, project_id, include_completed)
    stats = svc.sprint_stats(db, [s.id for s in sprints])
    return [sprint_out(db, s, stats[s.id]) for s in sprints]


@router.post("/projects/{project_id}/sprints", response_model=SprintOut, status_code=201)
def create_sprint(project_id: uuid.UUID, body: SprintCreate, db: DB, access: AccessDep):
    return sprint_out(db, svc.create_sprint(db, access, project_id, **body.model_dump()))


@router.patch("/sprints/{sprint_id}", response_model=SprintOut)
def update_sprint(sprint_id: uuid.UUID, body: SprintUpdate, db: DB, access: AccessDep):
    return sprint_out(db, svc.update_sprint(db, access, sprint_id, body.model_dump(exclude_unset=True)))


@router.delete("/sprints/{sprint_id}", status_code=204)
def delete_sprint(sprint_id: uuid.UUID, db: DB, access: AccessDep):
    svc.delete_sprint(db, access, sprint_id)
    return Response(status_code=204)


@router.post("/sprints/{sprint_id}/start", response_model=SprintOut)
def start_sprint(sprint_id: uuid.UUID, body: SprintStart, db: DB, access: AccessDep):
    return sprint_out(db, svc.start_sprint(db, access, sprint_id, **body.model_dump()))


@router.post("/sprints/{sprint_id}/complete", response_model=SprintCompleteOut)
def complete_sprint(sprint_id: uuid.UUID, body: SprintComplete, db: DB, access: AccessDep):
    return svc.complete_sprint(db, access, sprint_id, body.move_to)


@router.get("/sprints/{sprint_id}/report", response_model=SprintReportOut)
def sprint_report(sprint_id: uuid.UUID, db: DB, access: AccessDep):
    r = svc.sprint_report(db, access, sprint_id)
    return SprintReportOut(
        sprint=sprint_out(db, r["sprint"]),
        completed=summaries(db, r["completed"]),
        not_completed=summaries(db, r["not_completed"]),
        added_after_start=summaries(db, r["added_after_start"]),
        removed=summaries(db, r["removed"]),
    )


@router.get("/projects/{project_id}/backlog", response_model=BacklogOut)
def backlog(project_id: uuid.UUID, db: DB, access: AccessDep):
    b = svc.backlog(db, access, project_id)
    stats = svc.sprint_stats(db, [s.id for s in b["sprints"]])
    return BacklogOut(
        sprints=[
            BacklogSprint(sprint=sprint_out(db, s, stats[s.id]), issues=summaries(db, b["sprint_issues"][s.id]))
            for s in b["sprints"]
        ],
        backlog=summaries(db, b["backlog"]),
        epics=summaries(db, b["epics"]),
    )


# ---------------------------------------------------------------- workflow admin


@router.patch("/projects/{project_id}/workflow", response_model=WorkflowOut)
def set_enforcement(project_id: uuid.UUID, body: EnforcementIn, db: DB, access: AccessDep):
    return wf.set_enforcement(db, access, project_id, body.enforce_transitions)


@router.post("/projects/{project_id}/statuses", response_model=StatusOut, status_code=201)
def create_status(project_id: uuid.UUID, body: StatusCreate, db: DB, access: AccessDep):
    return wf.create_status(db, access, project_id, **body.model_dump())


@router.patch("/projects/{project_id}/statuses/{status_id}", response_model=StatusOut)
def update_status(project_id: uuid.UUID, status_id: uuid.UUID, body: StatusUpdate, db: DB, access: AccessDep):
    return wf.update_status(db, access, project_id, status_id, body.model_dump(exclude_unset=True))


@router.put("/projects/{project_id}/statuses/order", status_code=204)
def reorder_statuses(project_id: uuid.UUID, body: StatusOrder, db: DB, access: AccessDep):
    wf.reorder_statuses(db, access, project_id, body.status_ids)
    return Response(status_code=204)


@router.delete("/projects/{project_id}/statuses/{status_id}", status_code=204)
def delete_status(
    project_id: uuid.UUID,
    status_id: uuid.UUID,
    db: DB,
    access: AccessDep,
    replacement_id: uuid.UUID | None = Query(default=None),
):
    wf.delete_status(db, access, project_id, status_id, replacement_id)
    return Response(status_code=204)


@router.post("/projects/{project_id}/transitions", response_model=TransitionOut, status_code=201)
def create_transition(project_id: uuid.UUID, body: TransitionCreate, db: DB, access: AccessDep):
    return wf.create_transition(
        db,
        access,
        project_id,
        body.model_dump(mode="json") | {"from_status_id": body.from_status_id, "to_status_id": body.to_status_id},
    )


@router.patch("/projects/{project_id}/transitions/{transition_id}", response_model=TransitionOut)
def update_transition(
    project_id: uuid.UUID, transition_id: uuid.UUID, body: TransitionUpdate, db: DB, access: AccessDep
):
    return wf.update_transition(db, access, project_id, transition_id, body.model_dump(mode="json", exclude_unset=True))


@router.delete("/projects/{project_id}/transitions/{transition_id}", status_code=204)
def delete_transition(project_id: uuid.UUID, transition_id: uuid.UUID, db: DB, access: AccessDep):
    wf.delete_transition(db, access, project_id, transition_id)
    return Response(status_code=204)


@router.post("/projects/{project_id}/types", response_model=TypeOut, status_code=201)
def create_type(project_id: uuid.UUID, body: TypeCreate, db: DB, access: AccessDep):
    return wf.create_type(db, access, project_id, body.name, body.kind, body.color)


@router.patch("/projects/{project_id}/types/{type_id}", response_model=TypeOut)
def update_type(project_id: uuid.UUID, type_id: uuid.UUID, body: TypeUpdate, db: DB, access: AccessDep):
    return wf.update_type(db, access, project_id, type_id, body.name, body.color)


@router.delete("/projects/{project_id}/types/{type_id}", status_code=204)
def delete_type(project_id: uuid.UUID, type_id: uuid.UUID, db: DB, access: AccessDep):
    wf.delete_type(db, access, project_id, type_id)
    return Response(status_code=204)
