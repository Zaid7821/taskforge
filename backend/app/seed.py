"""Development seed: a demo organization with several people, a team, a goal and the sample project.

    uv run python -m app.seed            # password printed once (random unless SEED_PASSWORD is set)

Refuses to run when ENVIRONMENT=production. Everything is created through the service layer.
"""

import os
import secrets
import sys

from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import get_sessionmaker
from app.models import OrganizationMember, User, Workspace
from app.models.enums import OrgRole, WorkspaceRole
from app.services import auth, goals, orgs
from app.services.access import Access, Actor
from app.services.sample_data import create_sample_project

PEOPLE = [
    ("Priya Sharma", "priya@orbit.dev"),
    ("Alex Kim", "alex@orbit.dev"),
    ("Sam Okafor", "sam@orbit.dev"),
    ("Jordan Reyes", "jordan@orbit.dev"),
    ("Mei Lin", "mei@orbit.dev"),
]


def main() -> int:
    if get_settings().environment == "production":
        print("Refusing to seed demo users in production.", file=sys.stderr)
        return 1
    password = os.environ.get("SEED_PASSWORD") or f"Demo-{secrets.token_urlsafe(9)}"
    with get_sessionmaker()() as db, db.begin():
        if db.scalar(select(User.id).where(User.email == PEOPLE[0][1])):
            print("Demo data already exists (priya@orbit.dev). Drop the database to re-seed.")
            return 0
        users = [auth.register(db, email=email, password=password, full_name=name) for name, email in PEOPLE]
        owner = Actor(user=users[0])
        org = orgs.create_organization(db, owner, "Northwind Labs", "Engineering")
        access = Access(db, owner)
        ws = db.scalar(select(Workspace).where(Workspace.organization_id == org.id))
        for user in users[1:]:
            db.add(
                OrganizationMember(
                    organization_id=org.id,
                    user_id=user.id,
                    role=OrgRole.admin if user.email.startswith("alex") else OrgRole.member,
                )
            )
            db.flush()
            orgs.upsert_workspace_member(db, access, ws.id, user.id, WorkspaceRole.member)
        team = orgs.create_team(db, access, ws.id, "Mobile", "Builds the Atlas mobile app.", "#0ea5e9")
        for user in users[1:4]:
            orgs.add_team_member(db, access, team.id, user.id)
        project = create_sample_project(db, access, ws.id)
        goals.create_goal(
            db,
            access,
            ws.id,
            {
                "title": "Launch Atlas 2.0 to all customers",
                "description": "GA release with Google sign-in, offline sync and payments.",
                "status": "in_progress",
                "project_ids": [project.id],
            },
        )
    print("Seeded organization 'Northwind Labs' with project ATLAS.")
    print("Sign in as any of:", ", ".join(email for _, email in PEOPLE))
    print(f"Password: {password}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
