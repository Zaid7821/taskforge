"""Row-level security is a second wall: it must hold even for queries with no tenant predicate."""

import uuid

import pytest
from conftest import ok
from helpers import create_issue, create_project
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from app.core.db import get_sessionmaker


def _scoped(org_ids):
    session = get_sessionmaker()()
    session.execute(text("SELECT set_config('app.org_ids', :ids, true)"), {"ids": ",".join(org_ids)})
    return session


def test_unfiltered_queries_only_see_own_tenant(org_setup):
    a = org_setup("Alpha Inc")
    b = org_setup("Beta Inc")
    pa, pb = create_project(a, "AAA"), create_project(b, "BBB")
    create_issue(a["client"], pa["id"], "alpha secret")
    create_issue(b["client"], pb["id"], "beta secret")
    with _scoped([a["org"]["id"]]) as db:
        summaries = db.execute(text("SELECT summary FROM issues")).scalars().all()  # deliberately no WHERE
        assert summaries == ["alpha secret"]
        assert db.execute(text("SELECT count(*) FROM organizations")).scalar() == 1
        assert db.execute(text("SELECT count(*) FROM projects")).scalar() == 1
        db.rollback()


def test_writes_into_foreign_tenant_are_rejected(org_setup):
    a = org_setup("Alpha Inc")
    b = org_setup("Beta Inc")
    with _scoped([a["org"]["id"]]) as db:
        with pytest.raises(ProgrammingError):  # RLS WITH CHECK violation
            db.execute(
                text(
                    "INSERT INTO issue_labels (id, organization_id, workspace_id, name, color, created_at, updated_at) "
                    "VALUES (:id, :org, :ws, 'x', '#000000', now(), now())"
                ),
                {"id": uuid.uuid4(), "org": b["org"]["id"], "ws": b["ws"]["id"]},
            )
        db.rollback()


def test_api_requests_are_pinned(org_setup):
    a = org_setup("Alpha Inc")
    # Sanity: the normal API keeps working with RLS active (reads + writes in own tenant).
    p = create_project(a, "AAA")
    issue = create_issue(a["client"], p["id"], "works")
    assert ok(a["client"].get(f"/api/v1/issues/{issue['id']}"))["summary"] == "works"
