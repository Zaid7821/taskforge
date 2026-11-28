"""Comments (with @mentions), attachments, notifications, saved filters, global search."""

import hashlib
import os
import re
import secrets
import uuid
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import Forbidden, NotFound, ValidationFailed
from app.models import (
    Issue,
    IssueActivity,
    IssueAttachment,
    IssueComment,
    Notification,
    Project,
    SavedFilter,
    User,
)
from app.models.enums import ProjectRole, ProjectStatus, WorkspaceRole
from app.realtime.events import emit
from app.services import audit
from app.services.access import Access
from app.services.filters import compile_filter, compile_sort
from app.services.issues import watch, watcher_ids
from app.services.notify import notify
from app.services.projects import user_project_role

MENTION_RE = re.compile(r"@\[([^\]\n]{1,120})\]\(([0-9a-fA-F-]{36})\)")


def _writable(project: Project) -> None:
    if project.status == ProjectStatus.archived:
        raise ValidationFailed("This project is archived and read-only", code="project_archived")


def extract_mentions(body: str) -> list[uuid.UUID]:
    out = []
    for _, raw in MENTION_RE.findall(body or ""):
        try:
            out.append(uuid.UUID(raw))
        except ValueError:
            continue
    return list(dict.fromkeys(out))


# ---------------------------------------------------------------------------- comments


def list_comments(db: Session, access: Access, issue_id: uuid.UUID) -> list[IssueComment]:
    access.require_issue(issue_id)
    return list(
        db.scalars(select(IssueComment).where(IssueComment.issue_id == issue_id).order_by(IssueComment.created_at))
    )


def create_comment(db: Session, access: Access, issue_id: uuid.UUID, body: str) -> IssueComment:
    issue, project = access.require_issue(issue_id, ProjectRole.member)
    _writable(project)
    body = body.strip()
    if not body:
        raise ValidationFailed("Comment cannot be empty", code="empty_comment")
    comment = IssueComment(
        organization_id=issue.organization_id, issue_id=issue.id, author_id=access.actor.id, body=body
    )
    db.add(comment)
    db.flush()
    db.add(
        IssueActivity(
            organization_id=issue.organization_id,
            issue_id=issue.id,
            project_id=project.id,
            actor_id=access.actor.id,
            action="commented",
            meta={"comment_id": str(comment.id)},
            via_ai=access.actor.via_ai,
        )
    )
    # Mentions only notify people who can actually see the issue (no information leak).
    mentioned = [uid for uid in extract_mentions(body) if user_project_role(db, uid, project) is not None]
    name = access.actor.user.full_name
    notify(db, access.actor, mentioned, "mentioned", issue, f"{name} mentioned you on {issue.key}", body[:300])
    others = [uid for uid in watcher_ids(db, issue.id) if uid not in mentioned]
    notify(db, access.actor, others, "commented", issue, f"{name} commented on {issue.key}", body[:300])
    watch(db, issue, access.actor.id)
    emit(db, project.id, {"type": "comment.created", "issue_id": str(issue.id), "key": issue.key})
    return comment


def update_comment(db: Session, access: Access, comment_id: uuid.UUID, body: str) -> IssueComment:
    comment = db.get(IssueComment, comment_id)
    if comment is None:
        raise NotFound("Comment not found")
    issue, project = access.require_issue(comment.issue_id)
    _writable(project)
    if comment.author_id != access.actor.id:
        raise Forbidden("You can only edit your own comments")
    if not body.strip():
        raise ValidationFailed("Comment cannot be empty", code="empty_comment")
    comment.body = body.strip()
    comment.edited = True
    emit(db, project.id, {"type": "comment.updated", "issue_id": str(issue.id), "key": issue.key})
    return comment


def delete_comment(db: Session, access: Access, comment_id: uuid.UUID) -> None:
    comment = db.get(IssueComment, comment_id)
    if comment is None:
        raise NotFound("Comment not found")
    issue, project = access.require_issue(comment.issue_id)
    role = access.project_role(project)
    if comment.author_id != access.actor.id and role != ProjectRole.admin:
        raise Forbidden("You can only delete your own comments")
    audit.record(
        db, access.actor, "comment.deleted", "comment", comment.id, issue.organization_id, {"issue": issue.key}
    )
    db.delete(comment)
    emit(db, project.id, {"type": "comment.deleted", "issue_id": str(issue.id), "key": issue.key})


# ---------------------------------------------------------------------------- attachments

ALLOWED_EXT = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "gif": "image/gif",
    "webp": "image/webp",
    "pdf": "application/pdf",
    "txt": "text/plain",
    "md": "text/markdown",
    "csv": "text/csv",
    "log": "text/plain",
    "json": "application/json",
    "zip": "application/zip",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}
MAGIC = {
    "png": [b"\x89PNG\r\n\x1a\n"],
    "jpg": [b"\xff\xd8\xff"],
    "jpeg": [b"\xff\xd8\xff"],
    "gif": [b"GIF87a", b"GIF89a"],
    "webp": [b"RIFF"],
    "pdf": [b"%PDF-"],
    "zip": [b"PK\x03\x04", b"PK\x05\x06"],
    "docx": [b"PK\x03\x04"],
    "xlsx": [b"PK\x03\x04"],
    "pptx": [b"PK\x03\x04"],
}
TEXT_EXT = {"txt", "md", "csv", "log", "json"}
INLINE_TYPES = {"image/png", "image/jpeg", "image/gif", "image/webp"}


def sanitize_filename(name: str) -> str:
    name = os.path.basename(name.replace("\\", "/")).strip()
    name = re.sub(r"[^\w.\- ()]", "_", name)[:200].strip(". ")
    return name or "file"


def validate_upload(filename: str, data: bytes) -> tuple[str, str]:
    """Return (safe filename, server-determined content type) or raise."""
    max_bytes = get_settings().max_upload_bytes
    if not data:
        raise ValidationFailed("File is empty", code="empty_file")
    if len(data) > max_bytes:
        raise ValidationFailed(f"File exceeds the {max_bytes // (1024 * 1024)} MB limit", code="file_too_large")
    safe = sanitize_filename(filename)
    ext = safe.rsplit(".", 1)[-1].lower() if "." in safe else ""
    if ext not in ALLOWED_EXT:
        raise ValidationFailed(f"File type .{ext or '?'} is not allowed", code="file_type_not_allowed")
    if ext in MAGIC and not any(data.startswith(m) for m in MAGIC[ext]):
        raise ValidationFailed("File content does not match its extension", code="file_content_mismatch")
    if ext == "webp" and data[8:12] != b"WEBP":
        raise ValidationFailed("File content does not match its extension", code="file_content_mismatch")
    if ext in TEXT_EXT:
        try:
            data[:65536].decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValidationFailed("Text files must be UTF-8", code="file_content_mismatch") from exc
    return safe, ALLOWED_EXT[ext]


def _storage_root() -> Path:
    root = Path(get_settings().upload_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def add_attachment(db: Session, access: Access, issue_id: uuid.UUID, filename: str, data: bytes) -> IssueAttachment:
    issue, project = access.require_issue(issue_id, ProjectRole.member)
    _writable(project)
    safe, ctype = validate_upload(filename, data)
    key = f"{issue.organization_id}/{secrets.token_hex(16)}"
    path = _storage_root() / key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    att = IssueAttachment(
        organization_id=issue.organization_id,
        issue_id=issue.id,
        uploader_id=access.actor.id,
        filename=safe,
        content_type=ctype,
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        storage_key=key,
    )
    db.add(att)
    db.flush()
    db.add(
        IssueActivity(
            organization_id=issue.organization_id,
            issue_id=issue.id,
            project_id=project.id,
            actor_id=access.actor.id,
            action="attached",
            field="attachment",
            new_value=safe,
        )
    )
    emit(db, project.id, {"type": "issue.updated", "issue_id": str(issue.id), "key": issue.key})
    return att


def get_attachment(db: Session, access: Access, attachment_id: uuid.UUID) -> tuple[IssueAttachment, Path]:
    att = db.get(IssueAttachment, attachment_id)
    if att is None:
        raise NotFound("Attachment not found")
    access.require_issue(att.issue_id)
    root = _storage_root()
    path = (root / att.storage_key).resolve()
    if root not in path.parents or not path.is_file():
        raise NotFound("Attachment not found")
    return att, path


def delete_attachment(db: Session, access: Access, attachment_id: uuid.UUID) -> None:
    att, path = get_attachment(db, access, attachment_id)
    issue, project = access.require_issue(att.issue_id, ProjectRole.member)
    if att.uploader_id != access.actor.id and access.project_role(project) != ProjectRole.admin:
        raise Forbidden("Only the uploader or a project admin can delete this attachment")
    db.delete(att)
    db.flush()
    try:
        path.unlink()
    except OSError:
        pass
    audit.record(
        db, access.actor, "attachment.deleted", "attachment", att.id, issue.organization_id, {"file": att.filename}
    )


# ---------------------------------------------------------------------------- notifications


def list_notifications(
    db: Session, access: Access, unread_only: bool, limit: int
) -> list[tuple[Notification, str | None]]:
    q = (
        select(Notification, Issue.key)
        .outerjoin(Issue, Issue.id == Notification.issue_id)
        .where(Notification.user_id == access.actor.id)
        .order_by(Notification.created_at.desc())
        .limit(limit)
    )
    if unread_only:
        q = q.where(Notification.read_at.is_(None))
    return [(n, key) for n, key in db.execute(q).unique().all()]


def unread_count(db: Session, access: Access) -> int:
    return (
        db.scalar(select(func.count()).where(Notification.user_id == access.actor.id, Notification.read_at.is_(None)))
        or 0
    )


def mark_read(db: Session, access: Access, ids: list[uuid.UUID] | None, all_: bool) -> int:
    q = update(Notification).where(Notification.user_id == access.actor.id, Notification.read_at.is_(None))
    if not all_:
        if not ids:
            return 0
        q = q.where(Notification.id.in_(ids))
    return db.execute(q.values(read_at=datetime.now(UTC))).rowcount


# ---------------------------------------------------------------------------- saved filters


def list_saved_filters(
    db: Session, access: Access, workspace_id: uuid.UUID, project_id: uuid.UUID | None
) -> list[SavedFilter]:
    access.require_workspace(workspace_id)
    q = select(SavedFilter).where(
        SavedFilter.workspace_id == workspace_id,
        or_(SavedFilter.owner_id == access.actor.id, SavedFilter.is_shared.is_(True)),
    )
    if project_id is not None:
        q = q.where(SavedFilter.project_id == project_id)
    rows = list(db.scalars(q.order_by(SavedFilter.name)))
    # Hide filters scoped to projects the user can no longer see.
    return [f for f in rows if f.project_id is None or access.project_role(db.get(Project, f.project_id)) is not None]


def create_saved_filter(db: Session, access: Access, workspace_id: uuid.UUID, data: dict) -> SavedFilter:
    ws = access.require_workspace(workspace_id)
    if data.get("project_id"):
        project = access.require_project(data["project_id"])
        if project.workspace_id != ws.id:
            raise ValidationFailed("Project is not in this workspace", code="invalid_project")
    compile_filter(data["query"], access.actor.id)  # validate before storing
    compile_sort(data.get("sort") or None)
    f = SavedFilter(
        organization_id=ws.organization_id,
        workspace_id=ws.id,
        owner_id=access.actor.id,
        project_id=data.get("project_id"),
        name=data["name"].strip(),
        query=data["query"],
        sort=data.get("sort") or [],
        view=data.get("view", "list"),
        is_shared=bool(data.get("is_shared")),
    )
    db.add(f)
    db.flush()
    return f


def update_saved_filter(db: Session, access: Access, filter_id: uuid.UUID, changes: dict) -> SavedFilter:
    f = db.get(SavedFilter, filter_id)
    if f is None:
        raise NotFound("Filter not found")
    access.require_workspace(f.workspace_id)
    if f.owner_id != access.actor.id:
        raise Forbidden("Only the owner can edit this filter")
    if "query" in changes and changes["query"] is not None:
        compile_filter(changes["query"], access.actor.id)
    if "sort" in changes and changes["sort"] is not None:
        compile_sort(changes["sort"] or None)
    for k in ("name", "query", "sort", "view", "is_shared"):
        if k in changes and changes[k] is not None:
            setattr(f, k, changes[k])
    return f


def delete_saved_filter(db: Session, access: Access, filter_id: uuid.UUID) -> None:
    f = db.get(SavedFilter, filter_id)
    if f is None:
        raise NotFound("Filter not found")
    ws = access.require_workspace(f.workspace_id)
    if f.owner_id != access.actor.id and access.workspace_role(ws) != WorkspaceRole.admin:
        raise Forbidden("Only the owner or a workspace admin can delete this filter")
    db.delete(f)


# ---------------------------------------------------------------------------- global search


def global_search(db: Session, access: Access, workspace_id: uuid.UUID, q: str, limit: int = 10) -> dict:
    access.require_workspace(workspace_id)
    q = q.strip()[:200]
    if not q:
        return {"issues": [], "projects": []}
    project_ids = access.readable_project_ids(workspace_id)
    issues = []
    if project_ids:
        issues = list(
            db.scalars(
                select(Issue)
                .where(
                    Issue.project_id.in_(project_ids),
                    compile_filter({"field": "text", "op": "contains", "value": q}, access.actor.id),
                )
                .order_by(
                    (func.upper(Issue.key) == q.upper()).desc(),
                    func.ts_rank(Issue.search_vector, func.websearch_to_tsquery("english", q)).desc(),
                    Issue.updated_at.desc(),
                )
                .limit(limit)
            ).unique()
        )
    like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    projects = list(
        db.scalars(
            select(Project)
            .where(
                Project.id.in_(project_ids or [uuid.uuid4()]),
                or_(Project.name.ilike(like, escape="\\"), Project.key.ilike(like, escape="\\")),
            )
            .limit(5)
        )
    )
    return {"issues": issues, "projects": projects}


def user_brief(db: Session, user_id: uuid.UUID) -> User | None:
    return db.get(User, user_id)
