"""Request-scoped dependencies: DB session, current user, access resolver, cookies."""

import uuid
from typing import Annotated

from fastapi import Depends, Request, Response
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.errors import Unauthorized
from app.core.security import decode_token, new_opaque_token
from app.models import OrganizationMember, User
from app.services.access import Access, Actor

ACCESS_COOKIE = "orbit_access"
REFRESH_COOKIE = "orbit_refresh"
CSRF_COOKIE = "orbit_csrf"
CSRF_HEADER = "x-csrf-token"
REFRESH_PATH = "/api/v1/auth"

# scope="function": commit happens before the response is sent, so commit errors reach the client.
DB = Annotated[Session, Depends(get_db, scope="function")]


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _bearer(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip() or None
    return None


def get_current_user(request: Request, db: DB) -> User:
    token = _bearer(request) or request.cookies.get(ACCESS_COOKIE)
    if not token:
        raise Unauthorized("Not authenticated")
    payload = decode_token(token, "access")
    try:
        user_id = uuid.UUID(payload["sub"])
    except ValueError as exc:
        raise Unauthorized("Invalid token") from exc
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise Unauthorized("Not authenticated")
    request.state.user_id = str(user.id)
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_actor(request: Request, user: CurrentUser) -> Actor:
    return Actor(user=user, ip_address=client_ip(request))


CurrentActor = Annotated[Actor, Depends(get_actor)]


NO_ORG = "00000000-0000-0000-0000-000000000000"


def get_access(db: DB, actor: CurrentActor) -> Access:
    """Resolve access and pin this transaction to the caller's organizations (PostgreSQL RLS).

    Even if a query forgets its tenant predicate, rows from other organizations stay invisible.
    """
    org_ids = db.scalars(select(OrganizationMember.organization_id).where(OrganizationMember.user_id == actor.id)).all()
    db.execute(
        text("SELECT set_config('app.org_ids', :ids, true)"),
        {"ids": ",".join(str(o) for o in org_ids) or NO_ORG},
    )
    return Access(db, actor)


AccessDep = Annotated[Access, Depends(get_access)]


def set_auth_cookies(response: Response, access_token: str, refresh_token: str) -> None:
    s = get_settings()
    common = {"secure": s.cookie_secure, "samesite": "lax", "domain": s.cookie_domain}
    response.set_cookie(
        ACCESS_COOKIE, access_token, max_age=s.access_token_ttl_seconds, httponly=True, path="/", **common
    )
    response.set_cookie(
        REFRESH_COOKIE, refresh_token, max_age=s.refresh_token_ttl_seconds, httponly=True, path=REFRESH_PATH, **common
    )
    response.set_cookie(
        CSRF_COOKIE, new_opaque_token(), max_age=s.refresh_token_ttl_seconds, httponly=False, path="/", **common
    )


def clear_auth_cookies(response: Response) -> None:
    s = get_settings()
    for name, path in ((ACCESS_COOKIE, "/"), (REFRESH_COOKIE, REFRESH_PATH), (CSRF_COOKIE, "/")):
        response.delete_cookie(name, path=path, domain=s.cookie_domain)
