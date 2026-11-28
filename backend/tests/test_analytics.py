from datetime import UTC, date, datetime, timedelta

from conftest import ok
from helpers import config, create_issue, create_project, status_id
from sqlalchemy import text

from app.core.db import get_engine


def test_burndown_replays_activity(org_setup):
    s = org_setup()
    c = s["client"]
    p = create_project(s)
    cfg = config(c, p["id"])
    sprint = ok(c.post(f"/api/v1/projects/{p['id']}/sprints", json={}), 201)
    a = create_issue(c, p["id"], "A", story_points=5, sprint_id=sprint["id"])
    b = create_issue(c, p["id"], "B", story_points=3, sprint_id=sprint["id"])
    start = datetime.now(UTC).date() - timedelta(days=3)
    ok(
        c.post(
            f"/api/v1/sprints/{sprint['id']}/start",
            json={"start_date": start.isoformat(), "end_date": (start + timedelta(days=9)).isoformat()},
        )
    )
    ok(c.patch(f"/api/v1/issues/{a['id']}", json={"status_id": status_id(cfg, "Done")}))
    # Backdate: membership before day 0, A finished at day 1.
    day1 = datetime.combine(start + timedelta(days=1), datetime.min.time(), tzinfo=UTC) + timedelta(hours=12)
    with get_engine().begin() as conn:
        conn.execute(
            text("UPDATE sprint_issues SET added_at = :t WHERE sprint_id = :s"),
            {"t": day1 - timedelta(days=3), "s": sprint["id"]},
        )
        conn.execute(
            text("UPDATE issue_activity SET created_at = :t WHERE issue_id = :i AND field = 'status'"),
            {"t": day1, "i": a["id"]},
        )
        conn.execute(
            text("UPDATE issue_activity SET created_at = :t WHERE action = 'created'"), {"t": day1 - timedelta(days=4)}
        )
    bd = ok(c.get(f"/api/v1/sprints/{sprint['id']}/burndown"))
    days = {d["date"]: d for d in bd["days"]}
    assert bd["committed"] == 8.0
    assert days[start.isoformat()]["remaining"] == 8.0
    assert days[(start + timedelta(days=1)).isoformat()]["remaining"] == 3.0
    assert days[(start + timedelta(days=9)).isoformat()]["remaining"] is None  # future
    assert days[start.isoformat()]["ideal"] == 8.0 and days[(start + timedelta(days=9)).isoformat()]["ideal"] == 0.0
    _ = b


def test_overview_velocity_and_health(org_setup):
    s = org_setup()
    c = s["client"]
    p = ok(c.post(f"/api/v1/workspaces/{s['ws']['id']}/sample-project"), 201)
    ov = ok(c.get(f"/api/v1/projects/{p['id']}/analytics/overview"))
    assert ov["progress"]["total"] == 26
    assert sum(x["count"] for x in ov["distribution"]["status"]) == 26
    assert ov["overdue"] >= 1
    assert ov["health"]["suggested"] in ("on_track", "at_risk", "off_track") and ov["health"]["signals"]
    vel = ok(c.get(f"/api/v1/projects/{p['id']}/analytics/velocity"))
    assert len(vel["sprints"]) == 3 and all(x["completed"] > 0 for x in vel["sprints"])
    sprints = ok(c.get(f"/api/v1/projects/{p['id']}/sprints"))
    bd = ok(c.get(f"/api/v1/sprints/{sprints[0]['id']}/burndown"))
    remaining = [d["remaining"] for d in bd["days"]]
    assert remaining[0] > remaining[-1]  # completed sprint actually burned down
    ws = ok(c.get(f"/api/v1/workspaces/{s['ws']['id']}/analytics/overview"))
    assert ws["totals"]["issues"] == 26 and len(ws["trend"]) == 30


def test_goals(org_setup):
    s = org_setup()
    c = s["client"]
    p = create_project(s)
    g = ok(
        c.post(
            f"/api/v1/workspaces/{s['ws']['id']}/goals",
            json={"title": "Launch v2", "project_ids": [p["id"]], "target_date": date.today().isoformat()},
        ),
        201,
    )
    goals = ok(c.get(f"/api/v1/workspaces/{s['ws']['id']}/goals"))
    assert goals[0]["goal"]["id"] == g["id"] and goals[0]["projects"][0]["key"] == "WEB"
    ok(c.patch(f"/api/v1/goals/{g['id']}", json={"status": "in_progress"}))
