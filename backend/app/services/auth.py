"""Microsoft Entra sign-in → local session, refresh-token rotation and logout."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_sessionmaker
from app.core.errors import Unauthorized
from app.core.logging import log
from app.core.security import create_token, new_opaque_token, sha256_hex
from app.models import RefreshToken, User
from app.services.entra import EntraIdentity
from app.services.text import avatar_color_for


@dataclass
class IssuedTokens:
    access_token: str
    refresh_token: str
    user: User


def normalize_email(email: str) -> str:
    return email.strip().lower()


def get_user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(func.lower(User.email) == normalize_email(email)))


def upsert_entra_user(db: Session, identity: EntraIdentity) -> User:
    """Find the user by Entra object ID; else link a pre-existing account with the same email; else create.

    Name and email are refreshed from Entra on every sign-in, so the directory stays the source of truth.
    """
    user = db.scalar(select(User).where(User.entra_object_id == identity.object_id))
    by_email = get_user_by_email(db, identity.email)
    conflict = Unauthorized(
        "This email is already linked to another Microsoft account; ask an administrator",
        code="entra_account_conflict",
    )
    if user is None:
        if by_email is not None and by_email.entra_object_id is None:
            user = by_email
            user.entra_object_id = identity.object_id
            log.info("entra_account_linked", user_id=str(user.id))
        elif by_email is not None:
            # The email now belongs to a different directory object (e.g. a deleted and re-created account).
            raise conflict
        else:
            user = User(
                email=identity.email,
                full_name=identity.full_name,
                entra_object_id=identity.object_id,
                is_active=True,
                avatar_color=avatar_color_for(identity.email),
            )
            db.add(user)
    elif by_email is not None and by_email.id != user.id:
        raise conflict
    if not user.is_active:
        raise Unauthorized("Your aionos account is deactivated", code="account_inactive")
    user.email = identity.email
    user.full_name = identity.full_name
    user.last_login_at = datetime.now(UTC)
    db.flush()
    return user


def _issue_refresh(db: Session, user: User, family_id: uuid.UUID, user_agent: str | None, ip: str | None) -> str:
    raw = new_opaque_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            family_id=family_id,
            token_hash=sha256_hex(raw),
            expires_at=datetime.now(UTC) + timedelta(seconds=get_settings().refresh_token_ttl_seconds),
            user_agent=(user_agent or "")[:255] or None,
            ip_address=ip,
        )
    )
    return raw


def _access_for(user: User) -> str:
    return create_token(user.id, "access", get_settings().access_token_ttl_seconds)


def start_session(db: Session, user: User, *, user_agent: str | None, ip: str | None) -> IssuedTokens:
    refresh = _issue_refresh(db, user, uuid.uuid4(), user_agent, ip)
    return IssuedTokens(_access_for(user), refresh, user)


def rotate(db: Session, raw_refresh: str | None, *, user_agent: str | None, ip: str | None) -> IssuedTokens:
    """Exchange a refresh token for a new pair. Reuse of a used token revokes the whole family."""
    if not raw_refresh:
        raise Unauthorized("Missing refresh token")
    token = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == sha256_hex(raw_refresh)).with_for_update())
    now = datetime.now(UTC)
    if token is None or token.revoked_at is not None or token.expires_at <= now:
        raise Unauthorized("Session expired, please sign in again", code="session_expired")
    if token.used_at is not None:
        # Token replay: someone else may hold this family. Kill it in an independent
        # transaction, because raising below rolls back the request transaction. Roll the
        # request transaction back first so its row lock doesn't block the revocation.
        family_id = token.family_id
        db.rollback()
        with get_sessionmaker()() as side, side.begin():
            revoke_family(side, family_id)
        log.warning("refresh_token_reuse_detected", family_id=str(family_id))
        raise Unauthorized("Session expired, please sign in again", code="session_reused")
    user = db.get(User, token.user_id)
    if user is None or not user.is_active:
        raise Unauthorized("Session expired, please sign in again", code="session_expired")
    token.used_at = now
    refresh = _issue_refresh(db, user, token.family_id, user_agent, ip)
    return IssuedTokens(_access_for(user), refresh, user)


def revoke_family(db: Session, family_id: uuid.UUID) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )


def logout(db: Session, raw_refresh: str | None) -> None:
    if not raw_refresh:
        return
    token = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == sha256_hex(raw_refresh)))
    if token is not None:
        revoke_family(db, token.family_id)
