import uuid
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, File, Query, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.api.deps import DB, AccessDep
from app.api.v1.issues import summaries
from app.core import ratelimit
from app.core.config import get_settings
from app.core.errors import ValidationFailed
from app.schemas.common import ORM, UserBrief
from app.schemas.issues import AttachmentOut, IssueSummary
from app.services import collab as svc
from app.services.collab import INLINE_TYPES

router = APIRouter(tags=["collaboration"])


class CommentIn(BaseModel):
    body: str = Field(min_length=1, max_length=20_000)


class CommentOut(ORM):
    id: uuid.UUID
    issue_id: uuid.UUID
    author: UserBrief | None
    body: str
    edited: bool
    created_at: datetime
    updated_at: datetime


class NotificationOut(BaseModel):
    id: uuid.UUID
    kind: str
    title: str
    body: str | None
    actor: UserBrief | None
    issue_id: uuid.UUID | None
    issue_key: str | None
    project_id: uuid.UUID | None
    read_at: datetime | None
    created_at: datetime


class MarkReadIn(BaseModel):
    ids: list[uuid.UUID] | None = None
    all: bool = False


class SavedFilterIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    query: dict[str, Any]
    sort: list[dict[str, Any]] = Field(default_factory=list, max_length=3)
    view: Literal["list", "board"] = "list"
    project_id: uuid.UUID | None = None
    is_shared: bool = False


class SavedFilterUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    query: dict[str, Any] | None = None
    sort: list[dict[str, Any]] | None = None
    view: Literal["list", "board"] | None = None
    is_shared: bool | None = None


class SavedFilterOut(ORM):
    id: uuid.UUID
    name: str
    query: dict[str, Any]
    sort: list[dict[str, Any]]
    view: str
    project_id: uuid.UUID | None
    is_shared: bool
    owner_id: uuid.UUID


class SearchProject(ORM):
    id: uuid.UUID
    key: str
    name: str
    color: str


class GlobalSearchOut(BaseModel):
    issues: list[IssueSummary]
    projects: list[SearchProject]


# ---------------------------------------------------------------- comments


@router.get("/issues/{issue_id}/comments", response_model=list[CommentOut])
def list_comments(issue_id: uuid.UUID, db: DB, access: AccessDep):
    return svc.list_comments(db, access, issue_id)


@router.post("/issues/{issue_id}/comments", response_model=CommentOut, status_code=201)
def create_comment(issue_id: uuid.UUID, body: CommentIn, db: DB, access: AccessDep):
    ratelimit.hit("comment", str(access.actor.id), limit=30)
    return svc.create_comment(db, access, issue_id, body.body)


@router.patch("/comments/{comment_id}", response_model=CommentOut)
def update_comment(comment_id: uuid.UUID, body: CommentIn, db: DB, access: AccessDep):
    return svc.update_comment(db, access, comment_id, body.body)


@router.delete("/comments/{comment_id}", status_code=204)
def delete_comment(comment_id: uuid.UUID, db: DB, access: AccessDep):
    svc.delete_comment(db, access, comment_id)
    return Response(status_code=204)


# ---------------------------------------------------------------- attachments


@router.post("/issues/{issue_id}/attachments", response_model=AttachmentOut, status_code=201)
async def upload_attachment(issue_id: uuid.UUID, db: DB, access: AccessDep, file: UploadFile = File(...)):
    ratelimit.hit("upload", str(access.actor.id), limit=30)
    limit = get_settings().max_upload_bytes
    data = await file.read(limit + 1)  # never buffer more than the limit + 1 byte
    if len(data) > limit:
        raise ValidationFailed(f"File exceeds the {limit // (1024 * 1024)} MB limit", code="file_too_large")
    from starlette.concurrency import run_in_threadpool

    return await run_in_threadpool(svc.add_attachment, db, access, issue_id, file.filename or "file", data)


@router.get("/attachments/{attachment_id}/download")
def download_attachment(attachment_id: uuid.UUID, db: DB, access: AccessDep, inline: bool = False):
    att, path = svc.get_attachment(db, access, attachment_id)
    disposition = "inline" if inline and att.content_type in INLINE_TYPES else "attachment"
    return FileResponse(
        path,
        media_type=att.content_type,
        filename=att.filename,
        content_disposition_type=disposition,
        headers={
            "Content-Security-Policy": "default-src 'none'; sandbox",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, max-age=300",
        },
    )


@router.delete("/attachments/{attachment_id}", status_code=204)
def delete_attachment(attachment_id: uuid.UUID, db: DB, access: AccessDep):
    svc.delete_attachment(db, access, attachment_id)
    return Response(status_code=204)


# ---------------------------------------------------------------- notifications


@router.get("/notifications", response_model=list[NotificationOut])
def list_notifications(db: DB, access: AccessDep, unread_only: bool = False, limit: int = Query(default=50, le=200)):
    rows = svc.list_notifications(db, access, unread_only, limit)
    return [
        NotificationOut(
            id=n.id,
            kind=n.kind,
            title=n.title,
            body=n.body,
            actor=UserBrief.model_validate(n.actor) if n.actor else None,
            issue_id=n.issue_id,
            issue_key=key,
            project_id=n.project_id,
            read_at=n.read_at,
            created_at=n.created_at,
        )
        for n, key in rows
    ]


@router.get("/notifications/unread-count")
def unread_count(db: DB, access: AccessDep):
    return {"count": svc.unread_count(db, access)}


@router.post("/notifications/read")
def mark_read(body: MarkReadIn, db: DB, access: AccessDep):
    return {"updated": svc.mark_read(db, access, body.ids, body.all)}


# ---------------------------------------------------------------- saved filters & search


@router.get("/workspaces/{workspace_id}/filters", response_model=list[SavedFilterOut])
def list_filters(workspace_id: uuid.UUID, db: DB, access: AccessDep, project_id: uuid.UUID | None = None):
    return svc.list_saved_filters(db, access, workspace_id, project_id)


@router.post("/workspaces/{workspace_id}/filters", response_model=SavedFilterOut, status_code=201)
def create_filter(workspace_id: uuid.UUID, body: SavedFilterIn, db: DB, access: AccessDep):
    return svc.create_saved_filter(db, access, workspace_id, body.model_dump())


@router.patch("/filters/{filter_id}", response_model=SavedFilterOut)
def update_filter(filter_id: uuid.UUID, body: SavedFilterUpdate, db: DB, access: AccessDep):
    return svc.update_saved_filter(db, access, filter_id, body.model_dump(exclude_unset=True))


@router.delete("/filters/{filter_id}", status_code=204)
def delete_filter(filter_id: uuid.UUID, db: DB, access: AccessDep):
    svc.delete_saved_filter(db, access, filter_id)
    return Response(status_code=204)


@router.get("/workspaces/{workspace_id}/search", response_model=GlobalSearchOut)
def global_search(workspace_id: uuid.UUID, db: DB, access: AccessDep, q: str = Query(min_length=1, max_length=200)):
    result = svc.global_search(db, access, workspace_id, q)
    return GlobalSearchOut(issues=summaries(db, result["issues"]), projects=result["projects"])
