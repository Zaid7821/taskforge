"""Microsoft Entra ID sign-in: OpenID Connect authorization-code flow with PKCE.

The backend is a confidential client. It redirects the browser to the tenant's authorize endpoint,
redeems the returned code (client secret + PKCE verifier) at the token endpoint, and validates the
ID token's signature, issuer, audience, tenant, expiry and nonce before trusting any claim.
"""

import base64
import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Any
from urllib.parse import urlencode

import httpx
import jwt

from app.core.config import get_settings
from app.core.errors import Unauthorized
from app.core.logging import log

FLOW_TTL_SECONDS = 600
_FLOW_TYPE = "entra_flow"
_SCOPES = "openid profile email"


@dataclass(frozen=True)
class EntraIdentity:
    object_id: str
    tenant_id: str
    email: str
    full_name: str


def _authority() -> str:
    s = get_settings()
    return f"{s.entra_authority_host.rstrip('/')}/{s.entra_tenant_id}"


def expected_issuer() -> str:
    s = get_settings()
    return f"{s.entra_authority_host.rstrip('/')}/{s.entra_tenant_id}/v2.0"


def safe_next(path: str | None) -> str:
    """Only same-site relative paths; anything else (absolute, protocol-relative, backslash) → '/'."""
    if not path or not path.startswith("/") or path.startswith("//") or "\\" in path:
        return "/"
    return path


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def begin(next_path: str | None) -> tuple[str, str]:
    """Return (authorize URL, signed flow-state blob to keep in a short-lived cookie)."""
    s = get_settings()
    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = _b64url(hashlib.sha256(verifier.encode()).digest())
    now = datetime.now(UTC)
    flow = jwt.encode(
        {
            "type": _FLOW_TYPE,
            "state": state,
            "nonce": nonce,
            "verifier": verifier,
            "next": safe_next(next_path),
            "iat": now,
            "exp": now + timedelta(seconds=FLOW_TTL_SECONDS),
        },
        s.secret_key,
        algorithm="HS256",
    )
    query = urlencode(
        {
            "client_id": s.entra_client_id,
            "response_type": "code",
            "redirect_uri": s.entra_redirect_uri,
            "response_mode": "query",
            "scope": _SCOPES,
            "state": state,
            "nonce": nonce,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "prompt": "select_account",
        }
    )
    return f"{_authority()}/oauth2/v2.0/authorize?{query}", flow


def read_flow(flow_blob: str | None, state: str | None) -> dict[str, Any]:
    if not flow_blob or not state:
        raise Unauthorized("Sign-in session expired, please try again", code="sign_in_expired")
    try:
        flow = jwt.decode(flow_blob, get_settings().secret_key, algorithms=["HS256"], options={"require": ["exp"]})
    except jwt.PyJWTError as exc:
        raise Unauthorized("Sign-in session expired, please try again", code="sign_in_expired") from exc
    if flow.get("type") != _FLOW_TYPE or not secrets.compare_digest(str(flow.get("state", "")), state):
        raise Unauthorized("Sign-in could not be verified, please try again", code="sign_in_state_mismatch")
    return flow


def redeem_code(code: str, verifier: str) -> str:
    """Exchange the authorization code for tokens; returns the raw ID token."""
    s = get_settings()
    try:
        resp = httpx.post(
            f"{_authority()}/oauth2/v2.0/token",
            data={
                "grant_type": "authorization_code",
                "client_id": s.entra_client_id,
                "client_secret": s.entra_client_secret,
                "code": code,
                "redirect_uri": s.entra_redirect_uri,
                "code_verifier": verifier,
                "scope": _SCOPES,
            },
            timeout=15.0,
        )
    except httpx.HTTPError as exc:
        log.warning("entra_token_request_failed", error=type(exc).__name__)
        raise Unauthorized("Could not reach Microsoft sign-in, please try again", code="entra_unavailable") from exc
    body = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
    if resp.status_code != 200 or "id_token" not in body:
        # Log Entra's error code (e.g. invalid_client = wrong/expired secret) but never the secret itself.
        log.warning("entra_token_rejected", status=resp.status_code, error=body.get("error"))
        raise Unauthorized("Microsoft sign-in failed, please try again", code="entra_rejected")
    return body["id_token"]


@lru_cache
def _jwks_client() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"{_authority()}/discovery/v2.0/keys", cache_keys=True, lifespan=3600)


def signing_key(id_token: str) -> Any:
    try:
        return _jwks_client().get_signing_key_from_jwt(id_token).key
    except jwt.PyJWKClientError as exc:
        log.warning("entra_jwks_failed", error=str(exc))
        raise Unauthorized("Microsoft sign-in could not be verified", code="entra_invalid_token") from exc


def validate_id_token(id_token: str, nonce: str) -> EntraIdentity:
    s = get_settings()
    try:
        claims = jwt.decode(
            id_token,
            signing_key(id_token),
            algorithms=["RS256"],
            audience=s.entra_client_id,
            issuer=expected_issuer(),
            leeway=120,
            options={"require": ["exp", "iat", "iss", "aud", "sub", "oid", "tid", "nonce"]},
        )
    except jwt.PyJWTError as exc:
        log.warning("entra_id_token_invalid", error=type(exc).__name__)
        raise Unauthorized("Microsoft sign-in could not be verified", code="entra_invalid_token") from exc
    if claims["tid"].lower() != s.entra_tenant_id.lower():
        raise Unauthorized("This Microsoft account is not part of the organization", code="entra_wrong_tenant")
    if not secrets.compare_digest(str(claims["nonce"]), nonce):
        raise Unauthorized("Microsoft sign-in could not be verified", code="entra_invalid_token")
    # `email` is optional in Entra; within a single tenant the UPN (preferred_username) is admin-controlled.
    email = (claims.get("email") or claims.get("preferred_username") or "").strip().lower()
    if "@" not in email:
        raise Unauthorized("Your Microsoft account has no email address", code="entra_no_email")
    name = (claims.get("name") or "").strip() or email.split("@")[0]
    return EntraIdentity(object_id=claims["oid"], tenant_id=claims["tid"], email=email, full_name=name[:120])
