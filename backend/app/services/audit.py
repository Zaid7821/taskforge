"""Audit trail helper. Audit rows are written in the same transaction as the change."""

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditLog
from app.services.access import Actor


def record(
    db: Session,
    actor: Actor | None,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID | None,
    organization_id: uuid.UUID | None,
    data: dict[str, Any] | None = None,
) -> None:
    db.add(
        AuditLog(
            organization_id=organization_id,
            actor_id=actor.id if actor else None,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            data=data or {},
            ip_address=actor.ip_address if actor else None,
            via_ai=bool(actor and actor.via_ai),
            ai_proposal_id=actor.ai_proposal_id if actor else None,
        )
    )
