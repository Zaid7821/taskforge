"""Organizations, memberships, invitations, workspaces and teams."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import Conflict, Forbidden, NotFound, ValidationFailed
from app.core.security import new_opaque_token, sha256_hex
from app.models import (
    Invitation,
    IssueLabel,
    IssuePriority,
    Organization,
    OrganizationMember,
    Team,
    TeamMember,
    User,
    Workspace,
    WorkspaceMember,
)
from app.models.enums import OrgRole, WorkspaceRole
from app.services import audit
from app.services.access import ORG_RANK, Access, Actor
from app.services.text import random_suffix, slugify

DEFAULT_PRIORITIES = [
    ("Urgent", 4, "#ef4444"),
    ("High", 3, "#f97316"),
    ("Medium", 2, "#eab308"),
    ("Low", 1, "#3b82f6"),
    ("No priority", 0, "#94a3b8"),
]
DEFAULT_LABELS = [
    ("frontend", "#0ea5e9"),
    ("backend", "#8b5cf6"),
    ("design", "#ec4899"),
    ("infra", "#14b8a6"),
    ("customer", "#f59e0b"),
    ("tech-debt", "#64748b"),
]
INVITE_TTL = timedelta(days=7)


def _unique_org_slug(db: Session, name: str) -> str:
    base = slugify(name)
    slug = base
    while db.scalar(select(Organization.id).where(Organization.slug == slug)):
        slug = f"{base}-{random_suffix()}"
    return slug


def _unique_ws_slug(db: Session, org_id: uuid.UUID, name: str) -> str:
    base = slugify(name)
    slug = base
    while db.scalar(select(Workspace.id).where(Workspace.organization_id == org_id, Workspace.slug == slug)):
        slug = f"{base}-{random_suffix()}"
    return slug


# ---------------------------------------------------------------------------- organizations


def create_organization(db: Session, actor: Actor, name: str, workspace_name: str = "Engineering") -> Organization:
    org = Organization(name=name.strip(), slug=_unique_org_slug(db, name))
    db.add(org)
    db.flush()
    db.add(OrganizationMember(organization_id=org.id, user_id=actor.id, role=OrgRole.owner))
    for pname, level, color in DEFAULT_PRIORITIES:
        db.add(IssuePriority(organization_id=org.id, name=pname, level=level, color=color))
    db.flush()
    create_workspace(db, Access(db, actor), org.id, workspace_name, None)
    audit.record(db, actor, "organization.created", "organization", org.id, org.id, {"name": org.name})
    return org


def list_organizations(db: Session, user_id: uuid.UUID) -> list[tuple[Organization, OrgRole]]:
    rows = db.execute(
        select(Organization, OrganizationMember.role)
        .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
        .where(OrganizationMember.user_id == user_id)
        .order_by(Organization.name)
    ).all()
    return [(o, r) for o, r in rows]


def get_organization_by_slug(db: Session, access: Access, slug: str) -> tuple[Organization, OrgRole]:
    org = db.scalar(select(Organization).where(Organization.slug == slug))
    if org is None:
        raise NotFound("Organization not found")
    return org, access.require_org(org.id)


def update_organization(db: Session, access: Access, org_id: uuid.UUID, name: str) -> Organization:
    access.require_org(org_id, OrgRole.admin)
    org = db.get(Organization, org_id)
    assert org is not None
    org.name = name.strip()
    audit.record(db, access.actor, "organization.updated", "organization", org.id, org.id, {"name": org.name})
    return org


def list_org_members(db: Session, access: Access, org_id: uuid.UUID) -> list[OrganizationMember]:
    access.require_org(org_id)
    return list(
        db.scalars(
            select(OrganizationMember)
            .join(User, User.id == OrganizationMember.user_id)
            .where(OrganizationMember.organization_id == org_id)
            .order_by(User.full_name)
        )
    )


def _owner_count(db: Session, org_id: uuid.UUID) -> int:
    return (
        db.scalar(
            select(func.count()).where(
                OrganizationMember.organization_id == org_id, OrganizationMember.role == OrgRole.owner
            )
        )
        or 0
    )


def change_org_member_role(
    db: Session, access: Access, org_id: uuid.UUID, user_id: uuid.UUID, role: OrgRole
) -> OrganizationMember:
    actor_role = access.require_org(org_id, OrgRole.admin)
    member = db.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == org_id, OrganizationMember.user_id == user_id
        )
    )
    if member is None:
        raise NotFound("Member not found")
    # Only owners can grant or revoke ownership.
    if (role == OrgRole.owner or member.role == OrgRole.owner) and actor_role != OrgRole.owner:
        raise Forbidden("Only owners can change ownership")
    if member.role == OrgRole.owner and role != OrgRole.owner and _owner_count(db, org_id) <= 1:
        raise ValidationFailed("An organization must keep at least one owner", code="last_owner")
    old = member.role
    member.role = role
    audit.record(db, access.actor, "member.role_changed", "user", user_id, org_id, {"from": old, "to": role})
    return member


def remove_org_member(db: Session, access: Access, org_id: uuid.UUID, user_id: uuid.UUID) -> None:
    is_self = user_id == access.actor.id
    actor_role = access.require_org(org_id, OrgRole.guest if is_self else OrgRole.admin)
    member = db.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == org_id, OrganizationMember.user_id == user_id
        )
    )
    if member is None:
        raise NotFound("Member not found")
    if member.role == OrgRole.owner:
        if not is_self and actor_role != OrgRole.owner:
            raise Forbidden("Only owners can remove an owner")
        if _owner_count(db, org_id) <= 1:
            raise ValidationFailed("An organization must keep at least one owner", code="last_owner")
    # Remove dependent memberships inside this organization.
    for model in (WorkspaceMember, TeamMember):
        for row in db.scalars(select(model).where(model.organization_id == org_id, model.user_id == user_id)):
            db.delete(row)
    from app.models import ProjectMember  # local import to avoid a cycle in type checkers

    for row in db.scalars(
        select(ProjectMember).where(ProjectMember.organization_id == org_id, ProjectMember.user_id == user_id)
    ):
        db.delete(row)
    db.delete(member)
    audit.record(db, access.actor, "member.removed", "user", user_id, org_id)


# ---------------------------------------------------------------------------- invitations


def create_invitation(
    db: Session,
    access: Access,
    org_id: uuid.UUID,
    email: str,
    role: OrgRole,
    workspace_id: uuid.UUID | None,
) -> tuple[Invitation, str]:
    actor_role = access.require_org(org_id, OrgRole.admin)
    if role == OrgRole.owner and actor_role != OrgRole.owner:
        raise Forbidden("Only owners can invite owners")
    if workspace_id is not None:
        ws = access.require_workspace(workspace_id, WorkspaceRole.admin)
        if ws.organization_id != org_id:
            raise NotFound("Workspace not found")
    email = email.strip().lower()
    existing_member = db.scalar(
        select(OrganizationMember.id)
        .join(User, User.id == OrganizationMember.user_id)
        .where(OrganizationMember.organization_id == org_id, func.lower(User.email) == email)
    )
    if existing_member:
        raise Conflict("This person is already a member", code="already_member")
    raw = new_opaque_token()
    inv = Invitation(
        organization_id=org_id,
        email=email,
        role=role,
        workspace_id=workspace_id,
        token_hash=sha256_hex(raw),
        invited_by_id=access.actor.id,
        expires_at=datetime.now(UTC) + INVITE_TTL,
    )
    db.add(inv)
    db.flush()
    audit.record(db, access.actor, "invitation.created", "invitation", inv.id, org_id, {"email": email, "role": role})
    return inv, raw


def list_invitations(db: Session, access: Access, org_id: uuid.UUID) -> list[Invitation]:
    access.require_org(org_id, OrgRole.admin)
    return list(
        db.scalars(
            select(Invitation)
            .where(
                Invitation.organization_id == org_id,
                Invitation.accepted_at.is_(None),
                Invitation.revoked_at.is_(None),
            )
            .order_by(Invitation.created_at.desc())
        )
    )


def revoke_invitation(db: Session, access: Access, invitation_id: uuid.UUID) -> None:
    inv = db.get(Invitation, invitation_id)
    if inv is None:
        raise NotFound("Invitation not found")
    access.require_org(inv.organization_id, OrgRole.admin)
    inv.revoked_at = datetime.now(UTC)
    audit.record(db, access.actor, "invitation.revoked", "invitation", inv.id, inv.organization_id)


def _invitation_by_token(db: Session, raw: str) -> Invitation:
    inv = db.scalar(select(Invitation).where(Invitation.token_hash == sha256_hex(raw)))
    if inv is None or inv.revoked_at or inv.accepted_at or inv.expires_at <= datetime.now(UTC):
        raise NotFound("This invitation is invalid or has expired", code="invitation_invalid")
    return inv


def preview_invitation(db: Session, raw: str) -> tuple[Invitation, Organization]:
    inv = _invitation_by_token(db, raw)
    org = db.get(Organization, inv.organization_id)
    assert org is not None
    return inv, org


def accept_invitation(db: Session, actor: Actor, raw: str) -> Organization:
    inv = _invitation_by_token(db, raw)
    if inv.email != actor.user.email.lower():
        raise Forbidden("This invitation was sent to a different email address", code="invitation_email_mismatch")
    org = db.get(Organization, inv.organization_id)
    assert org is not None
    existing = db.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == org.id, OrganizationMember.user_id == actor.id
        )
    )
    if existing is None:
        db.add(OrganizationMember(organization_id=org.id, user_id=actor.id, role=inv.role))
    workspace_ids = (
        [inv.workspace_id]
        if inv.workspace_id
        else list(
            db.scalars(
                select(Workspace.id).where(Workspace.organization_id == org.id).order_by(Workspace.created_at).limit(1)
            )
        )
    )
    for ws_id in workspace_ids:
        if not db.scalar(
            select(WorkspaceMember.id).where(WorkspaceMember.workspace_id == ws_id, WorkspaceMember.user_id == actor.id)
        ):
            ws_role = WorkspaceRole.viewer if inv.role == OrgRole.guest else WorkspaceRole.member
            db.add(WorkspaceMember(organization_id=org.id, workspace_id=ws_id, user_id=actor.id, role=ws_role))
    inv.accepted_at = datetime.now(UTC)
    audit.record(db, actor, "invitation.accepted", "invitation", inv.id, org.id)
    return org


# ---------------------------------------------------------------------------- workspaces


def create_workspace(db: Session, access: Access, org_id: uuid.UUID, name: str, description: str | None) -> Workspace:
    access.require_org(org_id, OrgRole.admin)
    ws = Workspace(
        organization_id=org_id, name=name.strip(), slug=_unique_ws_slug(db, org_id, name), description=description
    )
    db.add(ws)
    db.flush()
    db.add(
        WorkspaceMember(organization_id=org_id, workspace_id=ws.id, user_id=access.actor.id, role=WorkspaceRole.admin)
    )
    for lname, color in DEFAULT_LABELS:
        db.add(IssueLabel(organization_id=org_id, workspace_id=ws.id, name=lname, color=color))
    access._ws_roles.pop(ws.id, None)
    audit.record(db, access.actor, "workspace.created", "workspace", ws.id, org_id, {"name": ws.name})
    return ws


def list_workspaces(db: Session, access: Access, org_id: uuid.UUID) -> list[tuple[Workspace, WorkspaceRole]]:
    access.require_org(org_id)
    result = []
    for ws in db.scalars(select(Workspace).where(Workspace.organization_id == org_id).order_by(Workspace.name)):
        role = access.workspace_role(ws)
        if role is not None:
            result.append((ws, role))
    return result


def get_workspace_by_slug(db: Session, access: Access, org_id: uuid.UUID, slug: str) -> Workspace:
    ws = db.scalar(select(Workspace).where(Workspace.organization_id == org_id, Workspace.slug == slug))
    if ws is None:
        raise NotFound("Workspace not found")
    return access.require_workspace(ws.id)


def update_workspace(
    db: Session, access: Access, workspace_id: uuid.UUID, name: str | None, description: str | None
) -> Workspace:
    ws = access.require_workspace(workspace_id, WorkspaceRole.admin)
    if name is not None:
        ws.name = name.strip()
    if description is not None:
        ws.description = description
    audit.record(db, access.actor, "workspace.updated", "workspace", ws.id, ws.organization_id)
    return ws


def list_workspace_members(db: Session, access: Access, workspace_id: uuid.UUID) -> list[WorkspaceMember]:
    access.require_workspace(workspace_id)
    return list(
        db.scalars(
            select(WorkspaceMember)
            .join(User, User.id == WorkspaceMember.user_id)
            .where(WorkspaceMember.workspace_id == workspace_id)
            .order_by(User.full_name)
        )
    )


def upsert_workspace_member(
    db: Session, access: Access, workspace_id: uuid.UUID, user_id: uuid.UUID, role: WorkspaceRole
) -> WorkspaceMember:
    ws = access.require_workspace(workspace_id, WorkspaceRole.admin)
    org_member = db.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == ws.organization_id, OrganizationMember.user_id == user_id
        )
    )
    if org_member is None:
        raise ValidationFailed("User must be a member of the organization first", code="not_org_member")
    if org_member.role == OrgRole.guest and role != WorkspaceRole.viewer:
        raise ValidationFailed("Guests can only be workspace viewers", code="guest_role")
    member = db.scalar(
        select(WorkspaceMember).where(WorkspaceMember.workspace_id == ws.id, WorkspaceMember.user_id == user_id)
    )
    if member is None:
        member = WorkspaceMember(organization_id=ws.organization_id, workspace_id=ws.id, user_id=user_id, role=role)
        db.add(member)
    else:
        member.role = role
    audit.record(db, access.actor, "workspace.member_set", "user", user_id, ws.organization_id, {"role": role})
    db.flush()
    return member


def remove_workspace_member(db: Session, access: Access, workspace_id: uuid.UUID, user_id: uuid.UUID) -> None:
    ws = access.require_workspace(workspace_id, WorkspaceRole.admin)
    member = db.scalar(
        select(WorkspaceMember).where(WorkspaceMember.workspace_id == ws.id, WorkspaceMember.user_id == user_id)
    )
    if member is None:
        raise NotFound("Member not found")
    db.delete(member)
    audit.record(db, access.actor, "workspace.member_removed", "user", user_id, ws.organization_id)


# ---------------------------------------------------------------------------- teams


def list_teams(db: Session, access: Access, workspace_id: uuid.UUID) -> list[tuple[Team, list[TeamMember]]]:
    access.require_workspace(workspace_id)
    teams = list(db.scalars(select(Team).where(Team.workspace_id == workspace_id).order_by(Team.name)))
    members = db.scalars(select(TeamMember).where(TeamMember.team_id.in_([t.id for t in teams]))).all() if teams else []
    by_team: dict[uuid.UUID, list[TeamMember]] = {t.id: [] for t in teams}
    for m in members:
        by_team[m.team_id].append(m)
    return [(t, by_team[t.id]) for t in teams]


def create_team(
    db: Session, access: Access, workspace_id: uuid.UUID, name: str, description: str | None, color: str
) -> Team:
    ws = access.require_workspace(workspace_id, WorkspaceRole.member)
    if db.scalar(select(Team.id).where(Team.workspace_id == ws.id, Team.name == name.strip())):
        raise Conflict("A team with this name already exists")
    team = Team(
        organization_id=ws.organization_id, workspace_id=ws.id, name=name.strip(), description=description, color=color
    )
    db.add(team)
    db.flush()
    db.add(TeamMember(organization_id=ws.organization_id, team_id=team.id, user_id=access.actor.id))
    audit.record(db, access.actor, "team.created", "team", team.id, ws.organization_id, {"name": team.name})
    return team


def _team_for_edit(db: Session, access: Access, team_id: uuid.UUID) -> Team:
    team = db.get(Team, team_id)
    if team is None:
        raise NotFound("Team not found")
    access.require_workspace(team.workspace_id, WorkspaceRole.member)
    return team


def update_team(db: Session, access: Access, team_id: uuid.UUID, **fields) -> Team:
    team = _team_for_edit(db, access, team_id)
    for k, v in fields.items():
        if v is not None:
            setattr(team, k, v.strip() if isinstance(v, str) and k == "name" else v)
    return team


def delete_team(db: Session, access: Access, team_id: uuid.UUID) -> None:
    team = db.get(Team, team_id)
    if team is None:
        raise NotFound("Team not found")
    access.require_workspace(team.workspace_id, WorkspaceRole.admin)
    db.delete(team)
    audit.record(db, access.actor, "team.deleted", "team", team.id, team.organization_id)


def add_team_member(db: Session, access: Access, team_id: uuid.UUID, user_id: uuid.UUID) -> TeamMember:
    team = _team_for_edit(db, access, team_id)
    if not db.scalar(
        select(WorkspaceMember.id).where(
            WorkspaceMember.workspace_id == team.workspace_id, WorkspaceMember.user_id == user_id
        )
    ) and not db.scalar(
        select(OrganizationMember.id).where(
            OrganizationMember.organization_id == team.organization_id,
            OrganizationMember.user_id == user_id,
            OrganizationMember.role.in_([OrgRole.owner, OrgRole.admin]),
        )
    ):
        raise ValidationFailed("User must be a member of the workspace", code="not_workspace_member")
    existing = db.scalar(select(TeamMember).where(TeamMember.team_id == team.id, TeamMember.user_id == user_id))
    if existing:
        return existing
    tm = TeamMember(organization_id=team.organization_id, team_id=team.id, user_id=user_id)
    db.add(tm)
    db.flush()
    return tm


def remove_team_member(db: Session, access: Access, team_id: uuid.UUID, user_id: uuid.UUID) -> None:
    team = _team_for_edit(db, access, team_id)
    tm = db.scalar(select(TeamMember).where(TeamMember.team_id == team.id, TeamMember.user_id == user_id))
    if tm is None:
        raise NotFound("Member not found")
    db.delete(tm)


def org_role_at_least(role: OrgRole, minimum: OrgRole) -> bool:
    return ORG_RANK[role] >= ORG_RANK[minimum]
