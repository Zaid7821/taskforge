import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from app.models.enums import OrgRole, WorkspaceRole
from app.schemas.common import ORM, UserBrief

HEX = r"^#[0-9a-fA-F]{6}$"


class OrgCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    workspace_name: str = Field(default="Engineering", min_length=2, max_length=120)


class OrgUpdate(BaseModel):
    name: str = Field(min_length=2, max_length=120)


class OrgOut(ORM):
    id: uuid.UUID
    name: str
    slug: str
    role: OrgRole
    created_at: datetime


class MemberOut(ORM):
    user: UserBrief
    role: OrgRole
    created_at: datetime


class RoleIn(BaseModel):
    role: OrgRole


class InvitationCreate(BaseModel):
    email: EmailStr
    role: OrgRole = OrgRole.member
    workspace_id: uuid.UUID | None = None


class InvitationOut(ORM):
    id: uuid.UUID
    email: str
    role: OrgRole
    workspace_id: uuid.UUID | None
    expires_at: datetime
    created_at: datetime


class InvitationCreated(InvitationOut):
    token: str
    accept_path: str


class InvitationPreview(BaseModel):
    organization_name: str
    email: str
    role: OrgRole


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)


class WorkspaceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)


class WorkspaceOut(ORM):
    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    slug: str
    description: str | None
    role: WorkspaceRole


class WorkspaceMemberIn(BaseModel):
    user_id: uuid.UUID
    role: WorkspaceRole = WorkspaceRole.member


class WorkspaceMemberOut(ORM):
    user: UserBrief
    role: WorkspaceRole


class TeamCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    color: str = Field(default="#0ea5e9", pattern=HEX)


class TeamUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    color: str | None = Field(default=None, pattern=HEX)


class TeamOut(ORM):
    id: uuid.UUID
    workspace_id: uuid.UUID
    name: str
    description: str | None
    color: str
    members: list[UserBrief]


class UserIdIn(BaseModel):
    user_id: uuid.UUID
