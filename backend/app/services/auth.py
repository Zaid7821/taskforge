"""Registration, login, refresh-token rotation and logout."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_sessionmaker
from app.core.errors import Conflict, Unauthorized
from app.core.logging import log
from app.core.security import (
    create_token,
    hash_password,
    needs_rehash,
    new_opaque_token,
    sha256_hex,
    verify_password,
)
from app.models import RefreshToken, User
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


def register(db: Session, *, email: str, password: str, full_name: str) -> User:
    email = normalize_email(email)
    if get_user_by_email(db, email):
        raise Conflict("An account with this email already exists", code="email_taken")
    user = User(
        email=email,
        full_name=full_name.strip(),
        password_hash=hash_password(password),
        avatar_color=avatar_color_for(email),
    )
    db.add(user)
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


def login(db: Session, *, email: str, password: str, user_agent: str | None, ip: str | None) -> IssuedTokens:
    user = get_user_by_email(db, email)
    # verify_password always runs a hash comparison so timing doesn't reveal account existence.
    if not verify_password(password, user.password_hash if user else None) or user is None or not user.is_active:
        raise Unauthorized("Incorrect email or password", code="invalid_credentials")
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    user.last_login_at = datetime.now(UTC)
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


def change_password(db: Session, user: User, current: str, new: str) -> None:
    if not verify_password(current, user.password_hash):
        raise Unauthorized("Current password is incorrect", code="invalid_credentials")
    user.password_hash = hash_password(new)
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
