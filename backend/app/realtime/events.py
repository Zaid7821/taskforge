"""Post-commit event publishing.

Services call ``emit(db, project_id, payload)`` during a transaction. Events are
buffered on the session and only published after a successful commit, so clients
are never told about changes that were rolled back.
"""

import json
import uuid
from collections.abc import Callable
from typing import Any

from sqlalchemy import event
from sqlalchemy.orm import Session

from app.core.logging import log

_KEY = "orbit_pending_events"
_publishers: list[Callable[[str, dict[str, Any]], None]] = []


def register_publisher(fn: Callable[[str, dict[str, Any]], None]) -> None:
    _publishers.append(fn)


def emit(db: Session, project_id: uuid.UUID, payload: dict[str, Any]) -> None:
    db.info.setdefault(_KEY, []).append((f"project:{project_id}", {**payload, "project_id": str(project_id)}))


def emit_user(db: Session, user_id: uuid.UUID, payload: dict[str, Any]) -> None:
    db.info.setdefault(_KEY, []).append((f"user:{user_id}", payload))


@event.listens_for(Session, "after_commit")
def _after_commit(session: Session) -> None:
    pending = session.info.pop(_KEY, [])
    for channel, payload in pending:
        for publish in _publishers:
            try:
                publish(channel, json.loads(json.dumps(payload, default=str)))
            except Exception as exc:  # never break a committed request because of fan-out
                log.warning("event_publish_failed", channel=channel, error=str(exc))


@event.listens_for(Session, "after_rollback")
def _after_rollback(session: Session) -> None:
    session.info.pop(_KEY, None)
