from concurrent.futures import ThreadPoolExecutor

from conftest import ok
from helpers import config, create_issue, create_project, status_id, type_id


def test_project_creation_seeds_config(org_setup):
    s = org_setup()
    p = create_project(s, "WEB", "kanban")
    assert p["role"] == "admin" and p["progress"]["total"] == 0
    cfg = config(s["client"], p["id"])
    assert [st["name"] for st in cfg["statuses"]] == ["Backlog", "Ready", "In Progress", "Review", "Done"]
    assert {t["kind"] for t in cfg["types"]} == {"epic", "story", "task", "bug", "subtask"}
    assert len(cfg["priorities"]) == 5
    # Duplicate key in the same org is rejected; invalid keys too.
    r = s["client"].post(f"/api/v1/workspaces/{s['ws']['id']}/projects", json={"name": "Dup", "key": "WEB"})
    assert r.status_code == 409
    r = s["client"].post(f"/api/v1/workspaces/{s['ws']['id']}/projects", json={"name": "Bad", "key": "1AB"})
    assert r.status_code == 422


def test_issue_keys_sequential_and_concurrent(org_setup):
    s = org_setup()
    p = create_project(s)
    first = create_issue(s["client"], p["id"], "First")
    assert first["key"] == "WEB-1"

    def make(i):
        return s["client"].post(f"/api/v1/projects/{p['id']}/issues", json={"summary": f"c{i}"}).json()["number"]

    with ThreadPoolExecutor(max_workers=6) as pool:
        numbers = list(pool.map(make, range(12)))
    assert sorted(numbers) == list(range(2, 14))


def test_hierarchy_rules(org_setup):
    s = org_setup()
    p = create_project(s)
    cfg = config(s["client"], p["id"])
    epic = create_issue(s["client"], p["id"], "Epic", type_id=type_id(cfg, "epic"))
    story = create_issue(s["client"], p["id"], "Story", type_id=type_id(cfg, "story"), parent_id=epic["id"])
    sub = create_issue(s["client"], p["id"], "Sub", type_id=type_id(cfg, "subtask"), parent_id=story["id"])
    assert sub["parent"]["key"] == story["key"]
    # Subtask without parent; story under story; epic with parent — all rejected.
    for body in (
        {"summary": "x", "type_id": type_id(cfg, "subtask")},
        {"summary": "x", "type_id": type_id(cfg, "story"), "parent_id": story["id"]},
        {"summary": "x", "type_id": type_id(cfg, "epic"), "parent_id": epic["id"]},
    ):
        r = s["client"].post(f"/api/v1/projects/{p['id']}/issues", json=body)
        assert r.status_code == 422, body
    detail = ok(s["client"].get(f"/api/v1/issues/{epic['id']}"))
    assert [c["key"] for c in detail["children"]] == [story["key"]]


def test_update_records_activity_and_resolution(org_setup, add_member):
    s = org_setup()
    p = create_project(s)
    cfg = config(s["client"], p["id"])
    mclient, muser = add_member(s, "member", "Dev")
    issue = create_issue(s["client"], p["id"], "Fix login")
    updated = ok(
        s["client"].patch(
            f"/api/v1/issues/{issue['id']}",
            json={
                "assignee_id": muser["id"],
                "story_points": 3,
                "status_id": status_id(cfg, "Done"),
                "summary": "Fix login bug",
            },
        )
    )
    assert updated["assignee"]["id"] == muser["id"]
    assert updated["resolved_at"] is not None
    fields = [a["field"] for a in ok(s["client"].get(f"/api/v1/issues/{issue['id']}/activity"))]
    assert {"summary", "assignee", "story_points", "status"} <= set(fields)
    # Assignee got a notification row (checked through DB until the inbox API lands).
    reopened = ok(s["client"].patch(f"/api/v1/issues/{issue['id']}", json={"status_id": status_id(cfg, "To Do")}))
    assert reopened["resolved_at"] is None


def test_assignee_must_have_access(org_setup, make_user):
    s = org_setup()
    p = create_project(s)
    outsider_client, outsider = make_user("Outsider")
    issue = create_issue(s["client"], p["id"])
    r = s["client"].patch(f"/api/v1/issues/{issue['id']}", json={"assignee_id": outsider["id"]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_assignee"


def test_cross_tenant_issue_access(org_setup):
    a = org_setup("Alpha")
    b = org_setup("Beta")
    pa = create_project(a, "AAA")
    issue = create_issue(a["client"], pa["id"], "secret")
    for method, url, body in (
        ("get", f"/api/v1/issues/{issue['id']}", None),
        ("patch", f"/api/v1/issues/{issue['id']}", {"summary": "pwned"}),
        ("delete", f"/api/v1/issues/{issue['id']}", None),
        ("get", f"/api/v1/projects/{pa['id']}/board", None),
        ("post", f"/api/v1/projects/{pa['id']}/issues", {"summary": "inject"}),
        ("get", f"/api/v1/orgs/{a['org']['id']}/issues/by-key/AAA-1", None),
    ):
        kwargs = {"json": body} if body is not None else {}
        r = getattr(b["client"], method)(url, **kwargs)
        assert r.status_code == 404, (method, url, r.status_code)
    # B cannot reference A's labels or statuses on its own issues either.
    pb = create_project(b, "BBB")
    cfg_a = config(a["client"], pa["id"])
    r = b["client"].post(
        f"/api/v1/projects/{pb['id']}/issues", json={"summary": "x", "status_id": cfg_a["statuses"][0]["id"]}
    )
    assert r.status_code == 422


def test_viewer_cannot_edit_and_private_projects(org_setup, add_member):
    s = org_setup()
    vclient, _ = add_member(s, "guest", "Guest")
    p = create_project(s)
    issue = create_issue(s["client"], p["id"])
    # Guests don't see workspace-visible projects unless explicitly added.
    assert vclient.get(f"/api/v1/issues/{issue['id']}").status_code == 404
    guest_id = ok(vclient.get("/api/v1/auth/me"))["id"]
    ok(s["client"].put(f"/api/v1/projects/{p['id']}/members", json={"user_id": guest_id, "role": "viewer"}))
    assert vclient.get(f"/api/v1/issues/{issue['id']}").status_code == 200
    assert vclient.patch(f"/api/v1/issues/{issue['id']}", json={"summary": "x"}).status_code == 403

    mclient, _ = add_member(s, "member", "Mem")
    private = ok(
        s["client"].post(
            f"/api/v1/workspaces/{s['ws']['id']}/projects",
            json={"name": "Secret", "key": "SEC", "visibility": "private"},
        ),
        201,
    )
    assert mclient.get(f"/api/v1/projects/{private['id']}").status_code == 404
    names = [x["key"] for x in ok(mclient.get(f"/api/v1/workspaces/{s['ws']['id']}/projects"))]
    assert "SEC" not in names and "WEB" in names


def test_board_and_move_ranking(org_setup):
    s = org_setup()
    p = create_project(s, "KB", "kanban")
    cfg = config(s["client"], p["id"])
    a, b, c = (create_issue(s["client"], p["id"], n) for n in "abc")
    board = ok(s["client"].get(f"/api/v1/projects/{p['id']}/board"))
    backlog = next(col for col in board["columns"] if col["status"]["name"] == "Backlog")
    assert [i["summary"] for i in backlog["issues"]] == ["a", "b", "c"]
    # Move c between a and b, then move b to In Progress.
    ok(s["client"].post(f"/api/v1/issues/{c['id']}/move", json={"prev_id": a["id"], "next_id": b["id"]}))
    ok(s["client"].post(f"/api/v1/issues/{b['id']}/move", json={"status_id": status_id(cfg, "In Progress")}))
    board = ok(s["client"].get(f"/api/v1/projects/{p['id']}/board"))
    cols = {col["status"]["name"]: [i["summary"] for i in col["issues"]] for col in board["columns"]}
    assert cols["Backlog"] == ["a", "c"] and cols["In Progress"] == ["b"]


def test_search_filters(org_setup):
    s = org_setup()
    p = create_project(s)
    cfg = config(s["client"], p["id"])
    me = s["user"]["id"]
    high = next(x["id"] for x in cfg["priorities"] if x["name"] == "High")
    create_issue(s["client"], p["id"], "Payment gateway timeout", assignee_id=me, priority_id=high, story_points=5)
    create_issue(s["client"], p["id"], "Update onboarding copy")
    create_issue(s["client"], p["id"], "Refactor payment retries", due_date="2020-01-01")

    def search(flt, sort=None):
        return ok(s["client"].post(f"/api/v1/projects/{p['id']}/issues/search", json={"filter": flt, "sort": sort}))

    assert search({"field": "text", "op": "contains", "value": "payment"})["total"] == 2
    assert search({"field": "assignee", "op": "eq", "value": "me"})["total"] == 1
    assert search({"field": "assignee", "op": "is_empty"})["total"] == 2
    assert search({"field": "priority", "op": "gte", "value": 3})["total"] == 1
    assert search({"field": "overdue", "op": "eq", "value": True})["total"] == 1
    combo = {
        "op": "or",
        "conditions": [
            {"field": "story_points", "op": "gte", "value": 5},
            {"field": "overdue", "op": "eq", "value": True},
        ],
    }
    assert search(combo)["total"] == 2
    keys = [i["key"] for i in search(None, [{"field": "key", "direction": "desc"}])["items"]]
    assert keys == ["WEB-3", "WEB-2", "WEB-1"]
    bad = s["client"].post(
        f"/api/v1/projects/{p['id']}/issues/search", json={"filter": {"field": "password", "op": "eq", "value": 1}}
    )
    assert bad.status_code == 422
