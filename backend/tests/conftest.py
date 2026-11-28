"""Test harness: real PostgreSQL (orbit_test), schema built by Alembic, tables truncated per test."""

import os

os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("SECRET_KEY", "test-secret-key-0123456789abcdefghijklmnop")
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://orbit:orbit_dev_password@localhost:5432/orbit_test")
os.environ.setdefault("REDIS_URL", "")
os.environ.setdefault("COOKIE_SECURE", "false")
os.environ.setdefault("UPLOAD_DIR", "/tmp/orbit-test-uploads")
os.environ.setdefault("LOG_LEVEL", "WARNING")

import itertools  # noqa: E402

import pytest  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from alembic import command  # noqa: E402
from app.core.db import get_engine  # noqa: E402
from app.core.ratelimit import reset_memory_limits  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402

_counter = itertools.count()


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
def make_user():
    def _make(name: str = "User", email: str | None = None) -> tuple[ApiClient, dict]:
        n = next(_counter)
        email = email or f"user{n}@example.com"
        client = ApiClient()
        user = _ok(
            client.post(
                "/api/v1/auth/register", json={"email": email, "password": "Corr3ct-horse!", "full_name": name}
            ),
            201,
        )
        return client, user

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
