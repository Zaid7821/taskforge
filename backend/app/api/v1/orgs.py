import uuid

from fastapi import APIRouter, Response

from app.api.deps import DB, AccessDep, CurrentActor
from app.models import User
from app.schemas.common import Message, UserBrief
from app.schemas.orgs import (
    InvitationCreate,
    InvitationCreated,
    InvitationOut,
    InvitationPreview,
    MemberOut,
    OrgCreate,
    OrgOut,
    OrgUpdate,
    RoleIn,
    TeamCreate,
    TeamOut,
    TeamUpdate,
    UserIdIn,
    WorkspaceCreate,
    WorkspaceMemberIn,
    WorkspaceMemberOut,
    WorkspaceOut,
    WorkspaceUpdate,
)
from app.services import orgs as svc
from app.services.access import Access

router = APIRouter(tags=["organizations"])


def _org_out(org, role) -> OrgOut:
    return OrgOut(id=org.id, name=org.name, slug=org.slug, role=role, created_at=org.created_at)


def _ws_out(ws, role) -> WorkspaceOut:
    return WorkspaceOut(
        id=ws.id, organization_id=ws.organization_id, name=ws.name, slug=ws.slug, description=ws.description, role=role
    )


# ---------------------------------------------------------------- organizations


@router.get("/orgs", response_model=list[OrgOut])
def list_orgs(db: DB, actor: CurrentActor):
    return [_org_out(o, r) for o, r in svc.list_organizations(db, actor.id)]


@router.post("/orgs", response_model=OrgOut, status_code=201)
def create_org(body: OrgCreate, db: DB, actor: CurrentActor):
    org = svc.create_organization(db, actor, body.name, body.workspace_name)
    return _org_out(org, "owner")


@router.get("/orgs/by-slug/{slug}", response_model=OrgOut)
def get_org_by_slug(slug: str, db: DB, access: AccessDep):
    org, role = svc.get_organization_by_slug(db, access, slug)
    return _org_out(org, role)


@router.patch("/orgs/{org_id}", response_model=OrgOut)
def update_org(org_id: uuid.UUID, body: OrgUpdate, db: DB, access: AccessDep):
    org = svc.update_organization(db, access, org_id, body.name)
    return _org_out(org, access.org_role(org_id))


@router.get("/orgs/{org_id}/members", response_model=list[MemberOut])
def list_members(org_id: uuid.UUID, db: DB, access: AccessDep):
    return svc.list_org_members(db, access, org_id)


@router.patch("/orgs/{org_id}/members/{user_id}", response_model=MemberOut)
def change_member_role(org_id: uuid.UUID, user_id: uuid.UUID, body: RoleIn, db: DB, access: AccessDep):
    return svc.change_org_member_role(db, access, org_id, user_id, body.role)


@router.delete("/orgs/{org_id}/members/{user_id}", status_code=204)
def remove_member(org_id: uuid.UUID, user_id: uuid.UUID, db: DB, access: AccessDep):
    svc.remove_org_member(db, access, org_id, user_id)
    return Response(status_code=204)


# ---------------------------------------------------------------- invitations


@router.get("/orgs/{org_id}/invitations", response_model=list[InvitationOut])
def list_invitations(org_id: uuid.UUID, db: DB, access: AccessDep):
    return svc.list_invitations(db, access, org_id)


@router.post("/orgs/{org_id}/invitations", response_model=InvitationCreated, status_code=201)
def create_invitation(org_id: uuid.UUID, body: InvitationCreate, db: DB, access: AccessDep):
    inv, raw = svc.create_invitation(db, access, org_id, body.email, body.role, body.workspace_id)
    # No email transport is configured: the admin shares the link. The raw token is shown once.
    return InvitationCreated(**InvitationOut.model_validate(inv).model_dump(), token=raw, accept_path=f"/invite/{raw}")


@router.delete("/invitations/{invitation_id}", status_code=204)
def revoke_invitation(invitation_id: uuid.UUID, db: DB, access: AccessDep):
    svc.revoke_invitation(db, access, invitation_id)
    return Response(status_code=204)


@router.get("/invitations/preview/{token}", response_model=InvitationPreview)
def preview_invitation(token: str, db: DB, actor: CurrentActor):
    inv, org = svc.preview_invitation(db, token)
    return InvitationPreview(organization_name=org.name, email=inv.email, role=inv.role)


@router.post("/invitations/accept/{token}", response_model=OrgOut)
def accept_invitation(token: str, db: DB, actor: CurrentActor):
    org = svc.accept_invitation(db, actor, token)
    return _org_out(org, Access(db, actor).org_role(org.id))


# ---------------------------------------------------------------- workspaces


@router.get("/orgs/{org_id}/workspaces", response_model=list[WorkspaceOut])
def list_workspaces(org_id: uuid.UUID, db: DB, access: AccessDep):
    return [_ws_out(ws, role) for ws, role in svc.list_workspaces(db, access, org_id)]


@router.post("/orgs/{org_id}/workspaces", response_model=WorkspaceOut, status_code=201)
def create_workspace(org_id: uuid.UUID, body: WorkspaceCreate, db: DB, access: AccessDep):
    ws = svc.create_workspace(db, access, org_id, body.name, body.description)
    return _ws_out(ws, "admin")


@router.get("/orgs/{org_id}/workspaces/by-slug/{slug}", response_model=WorkspaceOut)
def get_workspace_by_slug(org_id: uuid.UUID, slug: str, db: DB, access: AccessDep):
    ws = svc.get_workspace_by_slug(db, access, org_id, slug)
    return _ws_out(ws, access.workspace_role(ws))


@router.patch("/workspaces/{workspace_id}", response_model=WorkspaceOut)
def update_workspace(workspace_id: uuid.UUID, body: WorkspaceUpdate, db: DB, access: AccessDep):
    ws = svc.update_workspace(db, access, workspace_id, body.name, body.description)
    return _ws_out(ws, access.workspace_role(ws))


@router.get("/workspaces/{workspace_id}/members", response_model=list[WorkspaceMemberOut])
def list_workspace_members(workspace_id: uuid.UUID, db: DB, access: AccessDep):
    return svc.list_workspace_members(db, access, workspace_id)


@router.put("/workspaces/{workspace_id}/members", response_model=WorkspaceMemberOut)
def set_workspace_member(workspace_id: uuid.UUID, body: WorkspaceMemberIn, db: DB, access: AccessDep):
    return svc.upsert_workspace_member(db, access, workspace_id, body.user_id, body.role)


@router.delete("/workspaces/{workspace_id}/members/{user_id}", status_code=204)
def remove_workspace_member(workspace_id: uuid.UUID, user_id: uuid.UUID, db: DB, access: AccessDep):
    svc.remove_workspace_member(db, access, workspace_id, user_id)
    return Response(status_code=204)


# ---------------------------------------------------------------- teams


def _team_out(team, users) -> TeamOut:
    return TeamOut(
        id=team.id,
        workspace_id=team.workspace_id,
        name=team.name,
        description=team.description,
        color=team.color,
        members=[UserBrief.model_validate(u) for u in users],
    )


@router.get("/workspaces/{workspace_id}/teams", response_model=list[TeamOut])
def list_teams(workspace_id: uuid.UUID, db: DB, access: AccessDep):
    return [_team_out(t, [m.user for m in ms]) for t, ms in svc.list_teams(db, access, workspace_id)]


@router.post("/workspaces/{workspace_id}/teams", response_model=TeamOut, status_code=201)
def create_team(workspace_id: uuid.UUID, body: TeamCreate, db: DB, access: AccessDep):
    team = svc.create_team(db, access, workspace_id, body.name, body.description, body.color)
    return _team_out(team, [access.actor.user])


@router.patch("/teams/{team_id}", response_model=Message)
def update_team(team_id: uuid.UUID, body: TeamUpdate, db: DB, access: AccessDep):
    svc.update_team(db, access, team_id, **body.model_dump(exclude_unset=True))
    return Message(message="Team updated")


@router.delete("/teams/{team_id}", status_code=204)
def delete_team(team_id: uuid.UUID, db: DB, access: AccessDep):
    svc.delete_team(db, access, team_id)
    return Response(status_code=204)


@router.post("/teams/{team_id}/members", response_model=UserBrief, status_code=201)
def add_team_member(team_id: uuid.UUID, body: UserIdIn, db: DB, access: AccessDep):
    svc.add_team_member(db, access, team_id, body.user_id)
    return db.get(User, body.user_id)


@router.delete("/teams/{team_id}/members/{user_id}", status_code=204)
def remove_team_member(team_id: uuid.UUID, user_id: uuid.UUID, db: DB, access: AccessDep):
    svc.remove_team_member(db, access, team_id, user_id)
    return Response(status_code=204)
