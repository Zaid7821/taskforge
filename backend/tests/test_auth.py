import uuid
from urllib.parse import parse_qs, urlparse

from conftest import ApiClient, ok

from app.core.ranking import rank_after, rank_before, rank_between


def _error_of(resp):
    assert resp.status_code == 302, resp.text
    loc = urlparse(resp.headers["location"])
    assert loc.path == "/login", resp.headers["location"]
    return parse_qs(loc.query)["error"][0]


def test_entra_sign_in_creates_user_and_session(fake_entra):
    client = ApiClient()
    oid = str(uuid.uuid4())
    r = fake_entra.sign_in(client, oid=oid, email="Ada@Example.com", name="Ada Lovelace", next="/acme/eng/issues")
    assert r.status_code == 302 and r.headers["location"] == "/acme/eng/issues"
    me = ok(client.get("/api/v1/auth/me"))
    assert me["email"] == "ada@example.com" and me["full_name"] == "Ada Lovelace"
    assert "orbit_entra_flow" not in client.c.cookies

    ok(client.post("/api/v1/auth/logout"))
    assert client.get("/api/v1/auth/me").status_code == 401

    # Signing in again maps to the same user by object ID, and picks up a renamed account.
    again = ApiClient()
    fake_entra.sign_in(again, oid=oid, email="ada.l@example.com", name="Ada L.")
    me2 = ok(again.get("/api/v1/auth/me"))
    assert me2["id"] == me["id"] and me2["email"] == "ada.l@example.com" and me2["full_name"] == "Ada L."


def test_authorize_redirect_uses_pkce_and_tenant():
    c = ApiClient()
    r = c.c.get("/api/v1/auth/entra/login", follow_redirects=False)
    loc = urlparse(r.headers["location"])
    q = parse_qs(loc.query)
    assert loc.netloc == "login.microsoftonline.com"
    assert loc.path == "/11111111-2222-3333-4444-555555555555/oauth2/v2.0/authorize"
    assert q["code_challenge_method"] == ["S256"] and q["code_challenge"][0]
    assert q["redirect_uri"] == ["http://localhost:3000/api/v1/auth/entra/callback"]
    assert "orbit_entra_flow" in c.c.cookies


def test_password_endpoints_are_gone():
    c = ApiClient()
    for path in ("/api/v1/auth/login", "/api/v1/auth/register", "/api/v1/auth/change-password"):
        assert c.post(path, json={}).status_code in (404, 405)


def test_existing_account_is_linked_by_email(make_user, fake_entra):
    # A user row without an Entra link (e.g. migrated or seeded) is claimed on first Microsoft sign-in.
    from app.core.db import get_sessionmaker
    from app.models import User

    with get_sessionmaker()() as db, db.begin():
        db.add(User(email="legacy@example.com", full_name="Legacy", avatar_color="#000000"))
    c = ApiClient()
    fake_entra.sign_in(c, oid=str(uuid.uuid4()), email="LEGACY@example.com", name="Legacy User")
    assert ok(c.get("/api/v1/auth/me"))["email"] == "legacy@example.com"

    # A different directory object can't take over an already-linked email.
    intruder = ApiClient()
    r = fake_entra.sign_in(intruder, oid=str(uuid.uuid4()), email="legacy@example.com")
    assert _error_of(r) == "entra_account_conflict"


def test_rejects_other_tenant_audience_and_issuer(fake_entra):
    for claims, code in [
        ({"tid": "99999999-2222-3333-4444-555555555555"}, "entra_wrong_tenant"),
        ({"aud": "someone-elses-app"}, "entra_invalid_token"),
        ({"iss": "https://login.microsoftonline.com/99999999-2222-3333-4444-555555555555/v2.0"}, "entra_invalid_token"),
        ({"exp": 1}, "entra_invalid_token"),
        ({"email": None, "preferred_username": None}, "entra_no_email"),
    ]:
        r = fake_entra.sign_in(ApiClient(), oid=str(uuid.uuid4()), **{"email": "x@example.com", **claims})
        assert _error_of(r) == code, claims


def test_rejects_state_mismatch_missing_flow_and_bad_nonce(fake_entra):
    c = ApiClient()
    start = c.c.get("/api/v1/auth/entra/login", follow_redirects=False)
    q = parse_qs(urlparse(start.headers["location"]).query)
    fake_entra.codes["c1"] = {"token": fake_entra.id_token(q["nonce"][0], oid="o", email="a@example.com")}
    r = c.c.get("/api/v1/auth/entra/callback", params={"code": "c1", "state": "forged"}, follow_redirects=False)
    assert _error_of(r) == "sign_in_state_mismatch"

    # Callback without the flow cookie (e.g. a link replayed in another browser).
    r = ApiClient().c.get(
        "/api/v1/auth/entra/callback", params={"code": "c1", "state": q["state"][0]}, follow_redirects=False
    )
    assert _error_of(r) == "sign_in_expired"

    c2 = ApiClient()
    start = c2.c.get("/api/v1/auth/entra/login", follow_redirects=False)
    q = parse_qs(urlparse(start.headers["location"]).query)
    fake_entra.codes["c2"] = {"token": fake_entra.id_token("wrong-nonce", oid="o", email="a@example.com")}
    r = c2.c.get("/api/v1/auth/entra/callback", params={"code": "c2", "state": q["state"][0]}, follow_redirects=False)
    assert _error_of(r) == "entra_invalid_token"
    assert c2.get("/api/v1/auth/me").status_code == 401


def test_microsoft_error_and_open_redirects(fake_entra):
    r = ApiClient().c.get(
        "/api/v1/auth/entra/callback",
        params={"error": "access_denied", "error_description": "AADSTS50105: not assigned"},
        follow_redirects=False,
    )
    assert _error_of(r) == "entra_denied"
    for evil in ("https://evil.example", "//evil.example", "/\evil.example"):
        r = fake_entra.sign_in(ApiClient(), oid=str(uuid.uuid4()), email=f"{uuid.uuid4().hex}@example.com", next=evil)
        assert r.headers["location"] == "/", evil


def test_deactivated_user_cannot_sign_in(make_user, fake_entra):
    from app.core.db import get_sessionmaker
    from app.models import User

    with get_sessionmaker()() as db, db.begin():
        db.add(User(email="gone@example.com", full_name="Gone", avatar_color="#000000", is_active=False))
    r = fake_entra.sign_in(ApiClient(), oid=str(uuid.uuid4()), email="gone@example.com")
    assert _error_of(r) == "account_inactive"


def test_csrf_required_for_cookie_auth(make_user):
    client, _ = make_user()
    r = client.c.post("/api/v1/orgs", json={"name": "No CSRF"})  # raw client, no header
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "csrf_failed"


def test_refresh_rotation_and_reuse_detection(make_user):
    client, _ = make_user()
    old_refresh = client.c.cookies.get("orbit_refresh", path="/api/v1/auth")
    ok(client.post("/api/v1/auth/refresh"))
    new_refresh = client.c.cookies.get("orbit_refresh", path="/api/v1/auth")
    assert new_refresh and new_refresh != old_refresh

    # Replaying the old token revokes the whole family, including the new token.
    attacker = ApiClient()
    attacker.c.cookies.set("orbit_refresh", old_refresh, path="/api/v1/auth")
    attacker.c.cookies.set("orbit_csrf", "x")
    r = attacker.c.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": "x"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "session_reused"
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_ranking_properties():
    a = rank_after(None)
    b = rank_after(a)
    m = rank_between(a, b)
    assert a < m < b
    assert rank_before(a) < a


def test_dev_login_is_off_by_default(make_user):
    make_user("Dev", "dev@example.com")
    c = ApiClient()
    assert ok(c.get("/api/v1/auth/methods")) == {"entra": True, "dev_login": False, "access_code_required": False}
    assert c.post("/api/v1/auth/dev/users", json={}).status_code == 404
    assert c.post("/api/v1/auth/dev/login", json={"email": "dev@example.com"}).status_code == 404


def test_dev_login_when_enabled(make_user, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "dev_login", True)
    make_user("Dev", "dev@example.com")
    c = ApiClient()
    assert "dev@example.com" in [u["email"] for u in ok(c.post("/api/v1/auth/dev/users", json={}))]
    assert c.post("/api/v1/auth/dev/login", json={"email": "nobody@example.com"}).status_code == 401
    ok(c.post("/api/v1/auth/dev/login", json={"email": "DEV@example.com"}))
    assert ok(c.get("/api/v1/auth/me"))["email"] == "dev@example.com"


def test_dev_login_refused_in_production():
    import pytest
    from pydantic import ValidationError

    from app.core.config import Settings

    with pytest.raises(ValidationError, match="DEMO_ACCESS_CODE"):
        Settings(environment="production", dev_login=True, secret_key="x" * 40)
    with pytest.raises(ValidationError, match="DEMO_ACCESS_CODE"):
        Settings(environment="production", dev_login=True, secret_key="x" * 40, demo_access_code="short")
    # Demo mode with a strong code may start without Entra.
    s = Settings(
        environment="production",
        dev_login=True,
        secret_key="x" * 40,
        demo_access_code="c" * 24,
        entra_tenant_id="",
        entra_client_id="",
        entra_client_secret="",
    )
    assert not s.entra_configured


def test_demo_access_code_is_enforced(make_user, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "dev_login", True)
    monkeypatch.setattr(get_settings(), "demo_access_code", "correct-horse-battery-staple")
    make_user("Dev", "dev@example.com")
    c = ApiClient()
    assert ok(c.get("/api/v1/auth/methods"))["access_code_required"] is True
    assert c.post("/api/v1/auth/dev/users", json={}).status_code == 401
    assert c.post("/api/v1/auth/dev/users", json={"access_code": "wrong"}).status_code == 401
    r = c.post("/api/v1/auth/dev/login", json={"email": "dev@example.com", "access_code": "wrong"})
    assert r.status_code == 401 and c.get("/api/v1/auth/me").status_code == 401
    code = {"access_code": "correct-horse-battery-staple"}
    assert ok(c.post("/api/v1/auth/dev/users", json=code))
    ok(c.post("/api/v1/auth/dev/login", json={"email": "dev@example.com", **code}))
    assert ok(c.get("/api/v1/auth/me"))["email"] == "dev@example.com"


def test_plain_postgres_urls_use_psycopg_driver():
    from app.core.config import Settings

    for url in ("postgres://u:p@h:5432/db", "postgresql://u:p@h:5432/db"):
        assert Settings(database_url=url).database_url == "postgresql+psycopg://u:p@h:5432/db"
