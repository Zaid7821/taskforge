from conftest import ApiClient, ok

from app.core.ranking import rank_after, rank_before, rank_between


def test_register_login_me_logout(make_user):
    client, user = make_user("Ada", "ada@example.com")
    assert ok(client.get("/api/v1/auth/me"))["email"] == "ada@example.com"
    ok(client.post("/api/v1/auth/logout"))
    assert client.get("/api/v1/auth/me").status_code == 401

    fresh = ApiClient()
    r = fresh.post("/api/v1/auth/login", json={"email": "ADA@example.com", "password": "Corr3ct-horse!"})
    assert r.status_code == 200
    assert "orbit_access" in fresh.c.cookies


def test_duplicate_email_and_weak_password(make_user):
    make_user("A", "dup@example.com")
    c = ApiClient()
    r = c.post(
        "/api/v1/auth/register", json={"email": "DUP@example.com", "password": "Corr3ct-horse!", "full_name": "B"}
    )
    assert r.status_code == 409
    r = c.post("/api/v1/auth/register", json={"email": "x@example.com", "password": "short", "full_name": "B"})
    assert r.status_code == 422


def test_wrong_password_generic_error(make_user):
    make_user("A", "a@example.com")
    c = ApiClient()
    r1 = c.post("/api/v1/auth/login", json={"email": "a@example.com", "password": "nope-nope-1"})
    r2 = c.post("/api/v1/auth/login", json={"email": "ghost@example.com", "password": "nope-nope-1"})
    assert r1.status_code == r2.status_code == 401
    assert r1.json()["error"]["message"] == r2.json()["error"]["message"]


def test_login_rate_limit(make_user):
    make_user("A", "rl@example.com")
    c = ApiClient()
    codes = [
        c.post("/api/v1/auth/login", json={"email": "rl@example.com", "password": "wrong-pass-1"}).status_code
        for _ in range(12)
    ]
    assert 429 in codes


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


def test_change_password_revokes_other_sessions(make_user):
    client, user = make_user("P", "pw@example.com")
    other = ApiClient()
    ok(other.post("/api/v1/auth/login", json={"email": "pw@example.com", "password": "Corr3ct-horse!"}))
    ok(
        client.post(
            "/api/v1/auth/change-password",
            json={"current_password": "Corr3ct-horse!", "new_password": "N3w-password!!"},
        )
    )
    assert other.post("/api/v1/auth/refresh").status_code == 401
    assert ok(client.get("/api/v1/auth/me"))["id"] == user["id"]


def test_ranking_properties():
    a = rank_after(None)
    b = rank_after(a)
    m = rank_between(a, b)
    assert a < m < b
    assert rank_before(a) < a
