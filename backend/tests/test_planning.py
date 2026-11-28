from conftest import ok
from helpers import config, create_issue, create_project, status_id, type_id


def test_sprint_lifecycle(org_setup):
    s = org_setup()
    c = s["client"]
    p = create_project(s)
    cfg = config(c, p["id"])
    s1 = ok(c.post(f"/api/v1/projects/{p['id']}/sprints", json={"goal": "Ship login"}), 201)
    s2 = ok(c.post(f"/api/v1/projects/{p['id']}/sprints", json={}), 201)
    assert s1["name"] == "WEB Sprint 1" and s2["name"] == "WEB Sprint 2"
    a = create_issue(c, p["id"], "A", story_points=3, sprint_id=s1["id"])
    b = create_issue(c, p["id"], "B", story_points=5, sprint_id=s1["id"])
    create_issue(c, p["id"], "Backlog item")
    bl = ok(c.get(f"/api/v1/projects/{p['id']}/backlog"))
    assert [x["summary"] for x in bl["backlog"]] == ["Backlog item"]
    assert bl["sprints"][0]["sprint"]["points"] == 8

    started = ok(c.post(f"/api/v1/sprints/{s1['id']}/start", json={}))
    assert started["state"] == "active" and float(started["committed_points"]) == 8
    # Only one active sprint.
    r = c.post(f"/api/v1/sprints/{s2['id']}/start", json={})
    assert r.status_code == 409
    # Scrum board shows the active sprint.
    board = ok(c.get(f"/api/v1/projects/{p['id']}/board"))
    assert board["sprint"]["id"] == s1["id"]
    assert sum(len(col["issues"]) for col in board["columns"]) == 2

    late = create_issue(c, p["id"], "Scope creep", story_points=2)
    ok(c.patch(f"/api/v1/issues/{late['id']}", json={"sprint_id": s1["id"]}))
    ok(c.patch(f"/api/v1/issues/{a['id']}", json={"status_id": status_id(cfg, "Done")}))

    result = ok(c.post(f"/api/v1/sprints/{s1['id']}/complete", json={"move_to": s2["id"]}))
    assert result == {"completed_issues": 1, "carried_over": 2, "completed_points": 3.0}
    report = ok(c.get(f"/api/v1/sprints/{s1['id']}/report"))
    assert [i["summary"] for i in report["completed"]] == ["A"]
    assert {i["summary"] for i in report["not_completed"]} == {"B", "Scope creep"}
    assert [i["summary"] for i in report["added_after_start"]] == ["Scope creep"]
    moved = ok(c.get(f"/api/v1/issues/{b['id']}"))
    assert moved["sprint_id"] == s2["id"]


def test_sprint_permissions(org_setup, add_member):
    s = org_setup()
    p = create_project(s)
    mclient, _ = add_member(s, "member", "Mo")
    sprint = ok(mclient.post(f"/api/v1/projects/{p['id']}/sprints", json={}), 201)  # members can plan
    assert mclient.post(f"/api/v1/sprints/{sprint['id']}/start", json={}).status_code == 403  # admins start


def test_workflow_enforcement(org_setup, add_member):
    s = org_setup()
    c = s["client"]
    p = create_project(s)
    cfg = config(c, p["id"])
    todo, prog, review, done = (status_id(cfg, n) for n in ("To Do", "In Progress", "In Review", "Done"))
    # Enforcing without transitions is refused.
    assert c.patch(f"/api/v1/projects/{p['id']}/workflow", json={"enforce_transitions": True}).status_code == 422
    ok(c.post(f"/api/v1/projects/{p['id']}/transitions", json={"from_status_id": todo, "to_status_id": prog}), 201)
    ok(
        c.post(
            f"/api/v1/projects/{p['id']}/transitions",
            json={"from_status_id": prog, "to_status_id": review, "require_assignee": True},
        ),
        201,
    )
    ok(
        c.post(
            f"/api/v1/projects/{p['id']}/transitions",
            json={"from_status_id": review, "to_status_id": done, "allowed_roles": ["admin"]},
        ),
        201,
    )
    ok(c.post(f"/api/v1/projects/{p['id']}/transitions", json={"to_status_id": todo}), 201)  # from any
    ok(c.patch(f"/api/v1/projects/{p['id']}/workflow", json={"enforce_transitions": True}))

    mclient, muser = add_member(s, "member", "Dev")
    issue = create_issue(c, p["id"], "Work")
    # Skipping a step is refused via both PATCH and the board move endpoint.
    r = c.patch(f"/api/v1/issues/{issue['id']}", json={"status_id": done})
    assert r.status_code == 422 and r.json()["error"]["code"] == "transition_not_allowed"
    r = c.post(f"/api/v1/issues/{issue['id']}/move", json={"status_id": review})
    assert r.status_code == 422
    ok(mclient.patch(f"/api/v1/issues/{issue['id']}", json={"status_id": prog}))
    r = mclient.patch(f"/api/v1/issues/{issue['id']}", json={"status_id": review})
    assert r.status_code == 422 and "assignee" in r.json()["error"]["message"]
    ok(mclient.patch(f"/api/v1/issues/{issue['id']}", json={"assignee_id": muser["id"]}))
    ok(mclient.patch(f"/api/v1/issues/{issue['id']}", json={"status_id": review}))
    # Member role isn't allowed to close; admin is.
    r = mclient.patch(f"/api/v1/issues/{issue['id']}", json={"status_id": done})
    assert r.status_code == 422 and "role" in r.json()["error"]["message"]
    detail = ok(mclient.get(f"/api/v1/issues/{issue['id']}"))
    assert done not in detail["allowed_status_ids"] and todo in detail["allowed_status_ids"]
    ok(c.patch(f"/api/v1/issues/{issue['id']}", json={"status_id": done}))
    # Members cannot administer the workflow.
    assert (
        mclient.post(f"/api/v1/projects/{p['id']}/statuses", json={"name": "QA", "category": "in_progress"}).status_code
        == 403
    )


def test_status_admin(org_setup):
    s = org_setup()
    c = s["client"]
    p = create_project(s)
    cfg = config(c, p["id"])
    qa = ok(
        c.post(f"/api/v1/projects/{p['id']}/statuses", json={"name": "QA", "category": "in_progress", "wip_limit": 2}),
        201,
    )
    issue = create_issue(c, p["id"], "x", status_id=qa["id"])
    r = c.delete(f"/api/v1/projects/{p['id']}/statuses/{qa['id']}")
    assert r.status_code == 422 and r.json()["error"]["code"] == "replacement_required"
    ok(c.delete(f"/api/v1/projects/{p['id']}/statuses/{qa['id']}?replacement_id={status_id(cfg, 'To Do')}"))
    assert ok(c.get(f"/api/v1/issues/{issue['id']}"))["status_id"] == status_id(cfg, "To Do")
    # Can't remove the only Done status.
    r = c.delete(f"/api/v1/projects/{p['id']}/statuses/{status_id(cfg, 'Done')}")
    assert r.status_code == 422
    # Issue types: can't delete one in use or the last of its kind.
    assert c.delete(f"/api/v1/projects/{p['id']}/types/{type_id(cfg, 'epic')}").status_code == 422


def test_sample_project(org_setup):
    s = org_setup()
    p = ok(s["client"].post(f"/api/v1/workspaces/{s['ws']['id']}/sample-project"), 201)
    assert p["key"] == "ATLAS" and p["progress"]["total"] == 26
    sprints = ok(s["client"].get(f"/api/v1/projects/{p['id']}/sprints"))
    assert [sp["state"] for sp in sprints] == ["completed", "completed", "completed", "active", "planned"]
    assert all(sp["completed_points"] is not None for sp in sprints[:3])
    board = ok(s["client"].get(f"/api/v1/projects/{p['id']}/board"))
    assert board["sprint"]["state"] == "active"
    # A second sample project gets a fresh key.
    p2 = ok(s["client"].post(f"/api/v1/workspaces/{s['ws']['id']}/sample-project"), 201)
    assert p2["key"] == "ATLAS2"
