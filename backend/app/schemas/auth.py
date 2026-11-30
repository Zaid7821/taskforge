import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import ORM


class DevAccessIn(BaseModel):
    access_code: str = Field(default="", max_length=256)


class DevLoginIn(DevAccessIn):
    email: str = Field(min_length=3, max_length=320)


class UpdateProfileIn(BaseModel):
    avatar_color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")


class MeOut(ORM):
    id: uuid.UUID
    email: str
    full_name: str
    avatar_color: str
    created_at: datetime


class WsTicketOut(BaseModel):
    ticket: str
    expires_in: int
