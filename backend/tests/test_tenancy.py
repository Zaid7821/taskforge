from conftest import ok


def test_org_creation_seeds_workspace(org_setup):
    s = org_setup("Globex")
    assert s["org"]["role"] == "owner"
    assert s["ws"]["slug"] == "engineering"


def test_cross_tenant_access_is_404(org_setup):
    a = org_setup("A Corp")
    b = org_setup("B Corp")
    # B cannot see A's org, workspaces or members — and gets 404, not 403.
    for url in (
        f"/api/v1/orgs/{a['org']['id']}/workspaces",
        f"/api/v1/orgs/{a['org']['id']}/members",
        f"/api/v1/workspaces/{a['ws']['id']}/members",
        f"/api/v1/orgs/by-slug/{a['org']['slug']}",
    ):
        assert b["client"].get(url).status_code == 404, url
    assert b["client"].patch(f"/api/v1/workspaces/{a['ws']['id']}", json={"name": "pwned"}).status_code == 404


def test_invitation_flow_and_roles(org_setup, add_member, make_user):
    s = org_setup()
    mclient, muser = add_member(s, "member", "Mia")
    orgs = ok(mclient.get("/api/v1/orgs"))
    assert [o["role"] for o in orgs] == ["member"]
    # Member can see the workspace but cannot invite or rename the org.
    assert ok(mclient.get(f"/api/v1/orgs/{s['org']['id']}/workspaces"))[0]["role"] == "member"
    r = mclient.post(f"/api/v1/orgs/{s['org']['id']}/invitations", json={"email": "z@example.com"})
    assert r.status_code == 403
    assert mclient.patch(f"/api/v1/orgs/{s['org']['id']}", json={"name": "Nope"}).status_code == 403


def test_invitation_email_must_match(org_setup, make_user):
    s = org_setup()
    inv = ok(s["client"].post(f"/api/v1/orgs/{s['org']['id']}/invitations", json={"email": "right@example.com"}), 201)
    wrong, _ = make_user("Wrong", "wrong@example.com")
    r = wrong.post(f"/api/v1/invitations/accept/{inv['token']}")
    assert r.status_code == 403
    right, _ = make_user("Right", "right@example.com")
    ok(right.post(f"/api/v1/invitations/accept/{inv['token']}"))
    # Single use.
    assert right.post(f"/api/v1/invitations/accept/{inv['token']}").status_code == 404


def test_last_owner_protected(org_setup):
    s = org_setup()
    r = s["client"].patch(f"/api/v1/orgs/{s['org']['id']}/members/{s['user']['id']}", json={"role": "member"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "last_owner"


def test_admin_cannot_grant_ownership(org_setup, add_member):
    s = org_setup()
    aclient, _ = add_member(s, "admin", "Ann")
    _, muser = add_member(s, "member", "Max")
    r = aclient.patch(f"/api/v1/orgs/{s['org']['id']}/members/{muser['id']}", json={"role": "owner"})
    assert r.status_code == 403


def test_teams(org_setup, add_member):
    s = org_setup()
    _, muser = add_member(s, "member", "Tom")
    team = ok(s["client"].post(f"/api/v1/workspaces/{s['ws']['id']}/teams", json={"name": "Platform"}), 201)
    ok(s["client"].post(f"/api/v1/teams/{team['id']}/members", json={"user_id": muser["id"]}), 201)
    teams = ok(s["client"].get(f"/api/v1/workspaces/{s['ws']['id']}/teams"))
    assert {m["full_name"] for m in teams[0]["members"]} == {"Owner Acme", "Tom"}
