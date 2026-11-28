import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class UserBrief(ORM):
    id: uuid.UUID
    full_name: str
    email: str
    avatar_color: str


class Page[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int


class Message(BaseModel):
    message: str


class Timestamped(ORM):
    created_at: datetime
    updated_at: datetime
