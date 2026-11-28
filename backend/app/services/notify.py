"""In-app notifications (inbox)."""

import uuid
from collections.abc import Iterable

from sqlalchemy.orm import Session

from app.models import Issue, Notification
from app.realtime.events import emit_user
from app.services.access import Actor


def notify(
    db: Session,
    actor: Actor | None,
    recipients: Iterable[uuid.UUID | None],
    kind: str,
    issue: Issue,
    title: str,
    body: str | None = None,
) -> None:
    seen: set[uuid.UUID] = set()
    for uid in recipients:
        if uid is None or uid in seen or (actor and uid == actor.id):
            continue
        seen.add(uid)
        db.add(
            Notification(
                organization_id=issue.organization_id,
                user_id=uid,
                actor_id=actor.id if actor else None,
                kind=kind,
                issue_id=issue.id,
                project_id=issue.project_id,
                title=title[:255],
                body=(body or "")[:2000] or None,
            )
        )
        emit_user(db, uid, {"type": "notification", "kind": kind, "issue_key": issue.key})
