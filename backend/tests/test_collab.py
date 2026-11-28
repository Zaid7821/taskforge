import io

from conftest import ok
from fastapi.testclient import TestClient
from helpers import create_issue, create_project

from app.main import app

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def test_comments_mentions_and_notifications(org_setup, add_member, make_user):
    s = org_setup()
    p = create_project(s)
    mclient, muser = add_member(s, "member", "Mira")
    outsider_client, outsider = make_user("Outsider")
    issue = create_issue(s["client"], p["id"], "Investigate crash")
    body = f"@[Mira]({muser['id']}) can you look? cc @[Out]({outsider['id']})"
    c = ok(s["client"].post(f"/api/v1/issues/{issue['id']}/comments", json={"body": body}), 201)
    assert c["author"]["id"] == s["user"]["id"]
    notes = ok(mclient.get("/api/v1/notifications"))
    assert notes[0]["kind"] == "mentioned" and notes[0]["issue_key"] == "WEB-1"
    assert ok(mclient.get("/api/v1/notifications/unread-count"))["count"] == 1
    # Outsider was mentioned but has no access: no notification leaks the issue.
    assert ok(outsider_client.get("/api/v1/notifications")) == []
    ok(mclient.post("/api/v1/notifications/read", json={"all": True}))
    assert ok(mclient.get("/api/v1/notifications/unread-count"))["count"] == 0
    # Mira replies; the owner (a watcher as reporter) is notified of the comment.
    ok(mclient.post(f"/api/v1/issues/{issue['id']}/comments", json={"body": "On it"}), 201)
    assert ok(s["client"].get("/api/v1/notifications"))[0]["kind"] == "commented"
    # Only the author edits; others get 403.
    assert mclient.patch(f"/api/v1/comments/{c['id']}", json={"body": "hijack"}).status_code == 403
    assert ok(s["client"].patch(f"/api/v1/comments/{c['id']}", json={"body": "edited"}))["edited"] is True


def test_attachments_validation_and_access(org_setup):
    s = org_setup()
    other = org_setup("Other Co")
    p = create_project(s)
    issue = create_issue(s["client"], p["id"])
    url = f"/api/v1/issues/{issue['id']}/attachments"
    att = ok(s["client"].post(url, files={"file": ("screen.png", io.BytesIO(PNG), "image/png")}), 201)
    assert att["content_type"] == "image/png"
    # Disguised executable / HTML / path traversal are rejected or neutralised.
    bad = s["client"].post(url, files={"file": ("evil.png", io.BytesIO(b"MZ\x90\x00"), "image/png")})
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "file_content_mismatch"
    assert s["client"].post(url, files={"file": ("x.html", io.BytesIO(b"<script>"), "text/html")}).status_code == 422
    assert s["client"].post(url, files={"file": ("x.svg", io.BytesIO(b"<svg/>"), "image/svg+xml")}).status_code == 422
    trav = ok(s["client"].post(url, files={"file": ("../../etc/notes.txt", io.BytesIO(b"hello"), "text/plain")}), 201)
    assert trav["filename"] == "notes.txt"
    dl = s["client"].get(f"/api/v1/attachments/{att['id']}/download")
    assert dl.status_code == 200 and dl.content == PNG
    assert "attachment" in dl.headers["content-disposition"]
    assert other["client"].get(f"/api/v1/attachments/{att['id']}/download").status_code == 404


def test_saved_filters_and_search(org_setup, add_member):
    s = org_setup()
    p = create_project(s)
    create_issue(s["client"], p["id"], "Checkout button misaligned")
    create_issue(s["client"], p["id"], "Add checkout analytics")
    ws = s["ws"]["id"]
    f = ok(
        s["client"].post(
            f"/api/v1/workspaces/{ws}/filters",
            json={"name": "Checkout", "query": {"field": "text", "op": "contains", "value": "checkout"}},
        ),
        201,
    )
    bad = s["client"].post(
        f"/api/v1/workspaces/{ws}/filters", json={"name": "x", "query": {"field": "nope", "op": "eq"}}
    )
    assert bad.status_code == 422
    mclient, _ = add_member(s, "member", "Max")
    assert ok(mclient.get(f"/api/v1/workspaces/{ws}/filters")) == []  # private by default
    ok(s["client"].patch(f"/api/v1/filters/{f['id']}", json={"is_shared": True}))
    assert len(ok(mclient.get(f"/api/v1/workspaces/{ws}/filters"))) == 1
    res = ok(s["client"].get(f"/api/v1/workspaces/{ws}/search", params={"q": "WEB-2"}))
    assert res["issues"][0]["key"] == "WEB-2"
    res = ok(s["client"].get(f"/api/v1/workspaces/{ws}/search", params={"q": "project"}))
    assert res["projects"][0]["key"] == "WEB"


def test_websocket_requires_ticket_and_receives_events(org_setup):
    s = org_setup()
    p = create_project(s)
    ticket = ok(s["client"].post("/api/v1/auth/ws-ticket"))["ticket"]
    with TestClient(app) as tc:
        try:
            with tc.websocket_connect("/api/v1/ws?ticket=bogus") as ws:
                ws.receive_json()
            raise AssertionError("connection should be rejected")
        except Exception as exc:  # starlette raises WebSocketDisconnect on close
            assert "4401" in repr(exc) or "Disconnect" in type(exc).__name__
        with tc.websocket_connect(f"/api/v1/ws?ticket={ticket}") as ws:
            ws.send_json({"action": "subscribe", "project_id": p["id"]})
            assert ws.receive_json()["type"] == "subscribed"
            # Create an issue through the same app; the hub relays it after commit.
            tc.cookies.update(s["client"].c.cookies)
            r = tc.post(
                f"/api/v1/projects/{p['id']}/issues",
                json={"summary": "live"},
                headers={"X-CSRF-Token": s["client"].c.cookies.get("orbit_csrf")},
            )
            assert r.status_code == 201
            event = ws.receive_json()
            assert event["type"] == "issue.created" and event["key"] == "WEB-1"
