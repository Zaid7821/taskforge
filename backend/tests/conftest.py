"""Test harness: real PostgreSQL (orbit_test), schema built by Alembic, tables truncated per test."""

import os

os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("SECRET_KEY", "test-secret-key-0123456789abcdefghijklmnop")
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://orbit:orbit_dev_password@localhost:5432/orbit_test")
os.environ.setdefault("REDIS_URL", "")
os.environ.setdefault("COOKIE_SECURE", "false")
os.environ.setdefault("UPLOAD_DIR", "/tmp/orbit-test-uploads")
os.environ.setdefault("LOG_LEVEL", "WARNING")
os.environ.setdefault("ENTRA_TENANT_ID", "11111111-2222-3333-4444-555555555555")
os.environ.setdefault("ENTRA_CLIENT_ID", "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee")
os.environ.setdefault("ENTRA_CLIENT_SECRET", "test-client-secret")

import itertools  # noqa: E402
import time  # noqa: E402
import uuid  # noqa: E402
from urllib.parse import parse_qs, urlparse  # noqa: E402

import jwt  # noqa: E402
import pytest  # noqa: E402
from alembic.config import Config  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from alembic import command  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.core.db import get_engine  # noqa: E402
from app.core.ratelimit import reset_memory_limits  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402
from app.services import entra  # noqa: E402

_counter = itertools.count()
_IDP_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class FakeEntra:
    """Stands in for login.microsoftonline.com: mints RS256 ID tokens for codes the test hands out.

    Only the network calls are faked (code redemption + JWKS lookup); state, nonce, PKCE, signature,
    issuer, audience, tenant and expiry validation all run for real.
    """

    def __init__(self) -> None:
        self.codes: dict[str, dict] = {}

    def id_token(self, nonce: str, **overrides) -> str:
        s = get_settings()
        now = int(time.time())
        claims = {
            "iss": entra.expected_issuer(),
            "aud": s.entra_client_id,
            "tid": s.entra_tenant_id,
            "sub": uuid.uuid4().hex,
            "iat": now,
            "nbf": now,
            "exp": now + 3600,
            "nonce": nonce,
            "ver": "2.0",
        }
        claims.update(overrides)
        return jwt.encode({k: v for k, v in claims.items() if v is not None}, _IDP_KEY, algorithm="RS256")

    def redeem(self, code: str, verifier: str) -> str:
        entry = self.codes.pop(code, None)
        if entry is None:
            from app.core.errors import Unauthorized

            raise Unauthorized("bad code", code="entra_rejected")
        return entry["token"]

    def sign_in(self, client: "ApiClient", *, oid: str, email: str, name: str = "User", next: str = "/", **claims):
        """Drive the real /entra/login → Microsoft → /entra/callback round trip; returns the callback response."""
        start = client.c.get("/api/v1/auth/entra/login", params={"next": next}, follow_redirects=False)
        assert start.status_code == 302, start.text
        q = parse_qs(urlparse(start.headers["location"]).query)
        code = uuid.uuid4().hex
        token_claims = {"oid": oid, "email": email, "name": name, "preferred_username": email, **claims}
        self.codes[code] = {"token": self.id_token(q["nonce"][0], **token_claims)}
        return client.c.get(
            "/api/v1/auth/entra/callback", params={"code": code, "state": q["state"][0]}, follow_redirects=False
        )


@pytest.fixture(autouse=True)
def fake_entra(monkeypatch):
    fake = FakeEntra()
    monkeypatch.setattr(entra, "redeem_code", fake.redeem)
    monkeypatch.setattr(entra, "signing_key", lambda _token: _IDP_KEY.public_key())
    return fake


@pytest.fixture(scope="session", autouse=True)
def _schema():
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(os.path.dirname(__file__), "..", "alembic"))
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
def _clean():
    yield
    tables = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    with get_engine().begin() as conn:
        conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    reset_memory_limits()


class ApiClient:
    """TestClient wrapper that sends the CSRF header automatically, like the frontend does."""

    def __init__(self) -> None:
        self.c = TestClient(app)

    def _headers(self, extra=None):
        h = {}
        token = self.c.cookies.get("orbit_csrf")
        if token:
            h["X-CSRF-Token"] = token
        h.update(extra or {})
        return h

    def get(self, url, **kw):
        return self.c.get(url, **kw)

    def post(self, url, **kw):
        return self.c.post(url, headers=self._headers(kw.pop("headers", None)), **kw)

    def patch(self, url, **kw):
        return self.c.patch(url, headers=self._headers(kw.pop("headers", None)), **kw)

    def put(self, url, **kw):
        return self.c.put(url, headers=self._headers(kw.pop("headers", None)), **kw)

    def delete(self, url, **kw):
        return self.c.delete(url, headers=self._headers(kw.pop("headers", None)), **kw)


def _ok(resp, status=None):
    if status is not None:
        assert resp.status_code == status, resp.text
    else:
        assert resp.status_code < 300, resp.text
    return resp.json() if resp.content else None


@pytest.fixture
def make_user(fake_entra):
    def _make(name: str = "User", email: str | None = None) -> tuple[ApiClient, dict]:
        n = next(_counter)
        email = email or f"user{n}@example.com"
        client = ApiClient()
        resp = fake_entra.sign_in(client, oid=str(uuid.uuid4()), email=email, name=name)
        assert resp.status_code == 302 and resp.headers["location"] == "/", resp.headers.get("location")
        return client, _ok(client.get("/api/v1/auth/me"))

    return _make


@pytest.fixture
def org_setup(make_user):
    """An organization with an owner client, its default workspace."""

    def _setup(name: str = "Acme"):
        client, user = make_user("Owner " + name)
        org = _ok(client.post("/api/v1/orgs", json={"name": name}), 201)
        ws = _ok(client.get(f"/api/v1/orgs/{org['id']}/workspaces"))[0]
        return {"client": client, "user": user, "org": org, "ws": ws}

    return _setup


@pytest.fixture
def add_member(make_user):
    """Invite a fresh user into an org (optionally with a role) and accept."""

    def _add(setup, role: str = "member", name: str = "Member"):
        client, user = make_user(name)
        inv = _ok(
            setup["client"].post(
                f"/api/v1/orgs/{setup['org']['id']}/invitations",
                json={"email": user["email"], "role": role, "workspace_id": setup["ws"]["id"]},
            ),
            201,
        )
        _ok(client.post(f"/api/v1/invitations/accept/{inv['token']}"))
        return client, user

    return _add


ok = _ok
