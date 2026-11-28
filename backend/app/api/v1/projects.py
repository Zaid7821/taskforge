import uuid

from fastapi import APIRouter, Response
from sqlalchemy import select

from app.api.deps import DB, AccessDep
from app.models import IssueLabel, Project
from app.models.enums import WorkspaceRole
from app.schemas.common import Message, UserBrief
from app.schemas.issues import (
    LabelCreate,
    LabelOut,
    ProgressOut,
    ProjectConfigOut,
    ProjectCreate,
    ProjectMemberIn,
    ProjectMemberOut,
    ProjectOut,
    ProjectUpdateIn,
    ProjectUpdatePostIn,
    ProjectUpdatePostOut,
)
from app.services import issues as issue_svc
from app.services import projects as svc
from app.services.access import Access

router = APIRouter(tags=["projects"])


def project_out(db, access: Access, project: Project, progress=None) -> ProjectOut:
    prog = progress or svc.progress_for(db, [project.id])[project.id]
    data = {c: getattr(project, c) for c in ProjectOut.model_fields if hasattr(project, c) and c not in ("lead",)}
    return ProjectOut(
        **data,
        lead=UserBrief.model_validate(project.lead) if project.lead else None,
        role=access.project_role(project),
        progress=ProgressOut(**prog.__dict__, percent=prog.percent),
    )


@router.get("/workspaces/{workspace_id}/projects", response_model=list[ProjectOut])
def list_projects(workspace_id: uuid.UUID, db: DB, access: AccessDep, include_archived: bool = False):
    rows = svc.list_projects(db, access, workspace_id, include_archived)
    progress = svc.progress_for(db, [p.id for p, _ in rows])
    return [project_out(db, access, p, progress[p.id]) for p, _ in rows]


@router.post("/workspaces/{workspace_id}/projects", response_model=ProjectOut, status_code=201)
def create_project(workspace_id: uuid.UUID, body: ProjectCreate, db: DB, access: AccessDep):
    project = svc.create_project(db, access, workspace_id, **body.model_dump())
    return project_out(db, access, project)


@router.get("/workspaces/{workspace_id}/projects/by-key/{key}", response_model=ProjectOut)
def get_project_by_key(workspace_id: uuid.UUID, key: str, db: DB, access: AccessDep):
    return project_out(db, access, svc.get_project_by_key(db, access, workspace_id, key))


@router.get("/projects/{project_id}", response_model=ProjectOut)
def get_project(project_id: uuid.UUID, db: DB, access: AccessDep):
    return project_out(db, access, access.require_project(project_id))


@router.patch("/projects/{project_id}", response_model=ProjectOut)
def update_project(project_id: uuid.UUID, body: ProjectUpdateIn, db: DB, access: AccessDep):
    project = svc.update_project(db, access, project_id, body.model_dump(exclude_unset=True))
    return project_out(db, access, project)


@router.delete("/projects/{project_id}", status_code=204)
def delete_project(project_id: uuid.UUID, db: DB, access: AccessDep):
    svc.delete_project(db, access, project_id)
    return Response(status_code=204)


@router.get("/projects/{project_id}/config", response_model=ProjectConfigOut)
def project_config(project_id: uuid.UUID, db: DB, access: AccessDep):
    cfg = svc.project_config(db, access, project_id)
    cfg["project"] = project_out(db, access, cfg["project"])
    cfg["members"] = [
        ProjectMemberOut(user=UserBrief.model_validate(u), role=r, explicit=e) for u, r, e in cfg["members"]
    ]
    return cfg


@router.get("/projects/{project_id}/members", response_model=list[ProjectMemberOut])
def list_members(project_id: uuid.UUID, db: DB, access: AccessDep):
    return [
        ProjectMemberOut(user=UserBrief.model_validate(u), role=r, explicit=e)
        for u, r, e in svc.list_members(db, access, project_id)
    ]


@router.put("/projects/{project_id}/members", response_model=Message)
def set_member(project_id: uuid.UUID, body: ProjectMemberIn, db: DB, access: AccessDep):
    svc.set_member(db, access, project_id, body.user_id, body.role)
    return Message(message="Member saved")


@router.delete("/projects/{project_id}/members/{user_id}", status_code=204)
def remove_member(project_id: uuid.UUID, user_id: uuid.UUID, db: DB, access: AccessDep):
    svc.remove_member(db, access, project_id, user_id)
    return Response(status_code=204)


@router.get("/projects/{project_id}/updates", response_model=list[ProjectUpdatePostOut])
def list_updates(project_id: uuid.UUID, db: DB, access: AccessDep):
    return svc.list_updates(db, access, project_id)


@router.post("/projects/{project_id}/updates", response_model=ProjectUpdatePostOut, status_code=201)
def post_update(project_id: uuid.UUID, body: ProjectUpdatePostIn, db: DB, access: AccessDep):
    return svc.post_update(db, access, project_id, body.health, body.body)


# ---------------------------------------------------------------- labels


@router.get("/workspaces/{workspace_id}/labels", response_model=list[LabelOut])
def list_labels(workspace_id: uuid.UUID, db: DB, access: AccessDep):
    access.require_workspace(workspace_id)
    return db.scalars(select(IssueLabel).where(IssueLabel.workspace_id == workspace_id).order_by(IssueLabel.name)).all()


@router.post("/workspaces/{workspace_id}/labels", response_model=LabelOut, status_code=201)
def create_label(workspace_id: uuid.UUID, body: LabelCreate, db: DB, access: AccessDep):
    return issue_svc.create_label(db, access, workspace_id, body.name, body.color)


@router.delete("/labels/{label_id}", status_code=204)
def delete_label(label_id: uuid.UUID, db: DB, access: AccessDep):
    label = db.get(IssueLabel, label_id)
    if label is None:
        from app.core.errors import NotFound

        raise NotFound("Label not found")
    access.require_workspace(label.workspace_id, WorkspaceRole.admin)
    db.delete(label)
    return Response(status_code=204)


@router.post("/workspaces/{workspace_id}/sample-project", response_model=ProjectOut, status_code=201)
def create_sample_project(workspace_id: uuid.UUID, db: DB, access: AccessDep):
    from app.core import ratelimit
    from app.services.sample_data import create_sample_project as make

    ratelimit.hit("sample-project", str(access.actor.id), limit=5, window_seconds=3600)
    return project_out(db, access, make(db, access, workspace_id))


@router.get("/workspaces/{workspace_id}/issue-meta")
def workspace_issue_meta(workspace_id: uuid.UUID, db: DB, access: AccessDep):
    """Statuses, types and priorities for every project the caller can read (for cross-project lists)."""
    from app.models import IssuePriority, IssueStatus, IssueType
    from app.schemas.issues import PriorityOut, StatusOut, TypeOut

    ws = access.require_workspace(workspace_id)
    ids = access.readable_project_ids(workspace_id)
    projects = db.scalars(select(Project).where(Project.id.in_(ids or [uuid.uuid4()]))).all()
    wf_ids = [p.workflow_id for p in projects]
    return {
        "projects": [{"id": str(p.id), "key": p.key, "name": p.name, "color": p.color} for p in projects],
        "statuses": [
            StatusOut.model_validate(s)
            for s in db.scalars(select(IssueStatus).where(IssueStatus.workflow_id.in_(wf_ids or [uuid.uuid4()])))
        ],
        "types": [
            TypeOut.model_validate(t)
            for t in db.scalars(select(IssueType).where(IssueType.project_id.in_(ids or [uuid.uuid4()])))
        ],
        "priorities": [
            PriorityOut.model_validate(p)
            for p in db.scalars(
                select(IssuePriority)
                .where(IssuePriority.organization_id == ws.organization_id)
                .order_by(IssuePriority.level.desc())
            )
        ],
    }
