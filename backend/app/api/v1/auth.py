from urllib.parse import urlencode

from fastapi import APIRouter, Query, Request, Response
from fastapi.responses import RedirectResponse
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
from app.core.errors import AppError, NotFound, Unauthorized
from app.core.logging import log
from app.core.security import constant_time_equals, create_token
from app.models import Organization, OrganizationMember, User
from app.schemas.auth import DevAccessIn, DevLoginIn, MeOut, UpdateProfileIn, WsTicketOut
from app.schemas.common import Message
from app.services import auth as auth_service
from app.services import entra

router = APIRouter(prefix="/auth", tags=["auth"])


FLOW_COOKIE = "orbit_entra_flow"
FLOW_PATH = "/api/v1/auth/entra"


def _login_error(code: str) -> RedirectResponse:
    """Callback failures are browser navigations, so send the user back to the sign-in page."""
    resp = RedirectResponse(f"/login?{urlencode({'error': code})}", status_code=302)
    resp.delete_cookie(FLOW_COOKIE, path=FLOW_PATH, domain=get_settings().cookie_domain)
    return resp


@router.get("/methods")
def sign_in_methods():
    """Which sign-in options the login page should offer."""
    s = get_settings()
    return {
        "entra": s.entra_configured,
        "dev_login": s.dev_login,
        "access_code_required": s.dev_login and bool(s.demo_access_code.strip()),
    }


def _require_dev_login(request: Request, access_code: str) -> None:
    s = get_settings()
    if not s.dev_login:
        raise NotFound("Not found")
    ratelimit.hit("dev-login", client_ip(request) or "?", limit=s.login_rate_limit)
    expected = s.demo_access_code.strip()
    if expected and not constant_time_equals(access_code.strip(), expected):
        raise Unauthorized("Wrong access code", code="invalid_access_code")


@router.post("/dev/users")
def dev_users(body: DevAccessIn, request: Request, db: DB):
    """DEV_LOGIN only: the users you can sign in as."""
    _require_dev_login(request, body.access_code)
    rows = db.scalars(select(User).where(User.is_active.is_(True)).order_by(User.full_name).limit(100)).all()
    return [{"email": u.email, "full_name": u.full_name, "avatar_color": u.avatar_color} for u in rows]


@router.post("/dev/login", response_model=MeOut)
def dev_login(body: DevLoginIn, request: Request, response: Response, db: DB):
    """DEV_LOGIN only: sign in as an existing user without Microsoft (needs DEMO_ACCESS_CODE in production)."""
    _require_dev_login(request, body.access_code)
    user = auth_service.get_user_by_email(db, body.email)
    if user is None or not user.is_active:
        raise Unauthorized("No active user with that email", code="invalid_credentials")
    tokens = auth_service.start_session(db, user, user_agent=request.headers.get("user-agent"), ip=client_ip(request))
    log.warning("dev_login_used", user_id=str(user.id))
    set_auth_cookies(response, tokens.access_token, tokens.refresh_token)
    return tokens.user


@router.get("/entra/login", include_in_schema=True, response_class=RedirectResponse, status_code=302)
def entra_login(request: Request, next: str | None = Query(default=None, max_length=2048)):  # noqa: A002
    """Start Microsoft Entra ID sign-in: redirect the browser to the tenant's authorize endpoint."""
    s = get_settings()
    if not s.entra_configured:
        return _login_error("entra_not_configured")
    try:
        ratelimit.hit("entra-login", client_ip(request) or "?", limit=s.login_rate_limit)
    except AppError as exc:
        return _login_error(exc.code)
    url, flow = entra.begin(next)
    resp = RedirectResponse(url, status_code=302)
    resp.set_cookie(
        FLOW_COOKIE,
        flow,
        max_age=entra.FLOW_TTL_SECONDS,
        httponly=True,
        secure=s.cookie_secure,
        samesite="lax",  # the callback is a top-level GET navigation from Microsoft, so Lax cookies are sent
        path=FLOW_PATH,
        domain=s.cookie_domain,
    )
    return resp


@router.get("/entra/callback", include_in_schema=True, response_class=RedirectResponse, status_code=302)
def entra_callback(
    request: Request,
    db: DB,
    code: str | None = Query(default=None, max_length=4096),
    state: str | None = Query(default=None, max_length=512),
    error: str | None = Query(default=None, max_length=256),
    error_description: str | None = Query(default=None, max_length=2048),
):
    """Microsoft redirects here. Verify the flow, redeem the code, validate the ID token, start a session."""
    ip = client_ip(request) or "?"
    if not get_settings().entra_configured:
        return _login_error("entra_not_configured")
    if error:
        # e.g. access_denied when the user cancels or isn't assigned to the app in Entra.
        log.info("entra_sign_in_denied", error=error, description=(error_description or "")[:300])
        return _login_error("entra_denied")
    try:
        ratelimit.hit("entra-callback", ip, limit=get_settings().login_rate_limit)
        flow = entra.read_flow(request.cookies.get(FLOW_COOKIE), state)
        if not code:
            return _login_error("entra_denied")
        identity = entra.validate_id_token(entra.redeem_code(code, flow["verifier"]), flow["nonce"])
        user = auth_service.upsert_entra_user(db, identity)
        tokens = auth_service.start_session(db, user, user_agent=request.headers.get("user-agent"), ip=ip)
    except AppError as exc:
        db.rollback()
        return _login_error(exc.code)
    log.info("entra_sign_in", user_id=str(user.id))
    resp = RedirectResponse(entra.safe_next(flow.get("next")), status_code=302)
    resp.delete_cookie(FLOW_COOKIE, path=FLOW_PATH, domain=get_settings().cookie_domain)
    set_auth_cookies(resp, tokens.access_token, tokens.refresh_token)
    return resp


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
    if body.avatar_color is not None:
        user.avatar_color = body.avatar_color
    return user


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
