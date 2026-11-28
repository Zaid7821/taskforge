from fastapi import APIRouter, Request, Response
from sqlalchemy import select

from app.api.deps import (
    DB,
    REFRESH_COOKIE,
    CurrentUser,
    clear_auth_cookies,
    client_ip,
    set_auth_cookies,
)
from app.core import ratelimit
from app.core.config import get_settings
from app.core.security import create_token
from app.models import Organization, OrganizationMember
from app.schemas.auth import (
    ChangePasswordIn,
    LoginIn,
    MeOut,
    RegisterIn,
    UpdateProfileIn,
    WsTicketOut,
)
from app.schemas.common import Message
from app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=MeOut, status_code=201)
def register(body: RegisterIn, request: Request, response: Response, db: DB):
    ratelimit.hit("register", client_ip(request) or "?", limit=10, window_seconds=3600)
    auth_service.register(db, email=body.email, password=body.password, full_name=body.full_name)
    tokens = auth_service.login(
        db,
        email=body.email,
        password=body.password,
        user_agent=request.headers.get("user-agent"),
        ip=client_ip(request),
    )
    set_auth_cookies(response, tokens.access_token, tokens.refresh_token)
    return tokens.user


@router.post("/login", response_model=MeOut)
def login(body: LoginIn, request: Request, response: Response, db: DB):
    settings = get_settings()
    ip = client_ip(request) or "?"
    ratelimit.hit("login", f"{ip}:{body.email.lower()}", limit=settings.login_rate_limit)
    ratelimit.hit("login-ip", ip, limit=settings.login_rate_limit * 5)
    tokens = auth_service.login(
        db, email=body.email, password=body.password, user_agent=request.headers.get("user-agent"), ip=ip
    )
    set_auth_cookies(response, tokens.access_token, tokens.refresh_token)
    return tokens.user


@router.post("/refresh", response_model=MeOut)
def refresh(request: Request, response: Response, db: DB):
    ratelimit.hit("refresh", client_ip(request) or "?", limit=60)
    tokens = auth_service.rotate(
        db, request.cookies.get(REFRESH_COOKIE), user_agent=request.headers.get("user-agent"), ip=client_ip(request)
    )
    set_auth_cookies(response, tokens.access_token, tokens.refresh_token)
    return tokens.user


@router.post("/logout", response_model=Message)
def logout(request: Request, response: Response, db: DB):
    auth_service.logout(db, request.cookies.get(REFRESH_COOKIE))
    clear_auth_cookies(response)
    return Message(message="Signed out")


@router.get("/me", response_model=MeOut)
def me(user: CurrentUser):
    return user


@router.patch("/me", response_model=MeOut)
def update_me(body: UpdateProfileIn, user: CurrentUser):
    if body.full_name is not None:
        user.full_name = body.full_name.strip()
    if body.avatar_color is not None:
        user.avatar_color = body.avatar_color
    return user


@router.post("/change-password", response_model=Message)
def change_password(body: ChangePasswordIn, request: Request, response: Response, user: CurrentUser, db: DB):
    ratelimit.hit("change-password", str(user.id), limit=5)
    auth_service.change_password(db, user, body.current_password, body.new_password)
    tokens = auth_service.login(
        db,
        email=user.email,
        password=body.new_password,
        user_agent=request.headers.get("user-agent"),
        ip=client_ip(request),
    )
    set_auth_cookies(response, tokens.access_token, tokens.refresh_token)
    return Message(message="Password changed; other sessions were signed out")


@router.post("/ws-ticket", response_model=WsTicketOut)
def ws_ticket(user: CurrentUser):
    ttl = get_settings().ws_ticket_ttl_seconds
    return WsTicketOut(ticket=create_token(user.id, "ws", ttl), expires_in=ttl)


@router.get("/session", tags=["auth"])
def session_summary(user: CurrentUser, db: DB):
    """Bootstrap payload for the frontend: the user plus their organizations."""
    rows = db.execute(
        select(Organization, OrganizationMember.role)
        .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
        .where(OrganizationMember.user_id == user.id)
        .order_by(Organization.name)
    ).all()
    return {
        "user": MeOut.model_validate(user).model_dump(mode="json"),
        "organizations": [{"id": str(o.id), "name": o.name, "slug": o.slug, "role": r} for o, r in rows],
    }
