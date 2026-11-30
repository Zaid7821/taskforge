"""Development seed: a demo organization with several people, a team, a goal and the sample project.

    SEED_OWNER_EMAIL=you@yourcompany.com uv run python -m app.seed

SEED_OWNER_EMAIL is your Microsoft Entra sign-in email: you become the owner of the demo organization and
your account is linked the first time you sign in with Microsoft. Without it the owner is the demo user
priya@orbit.dev. With DEV_LOGIN=true every demo user can be signed in as from the login page.
Refuses to run when ENVIRONMENT=production.
"""

import os
import sys

from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import get_sessionmaker
from app.models import OrganizationMember, User, Workspace
from app.models.enums import OrgRole, WorkspaceRole
from app.services import goals, orgs
from app.services.access import Access, Actor
from app.services.auth import get_user_by_email, normalize_email
from app.services.sample_data import create_sample_project
from app.services.text import avatar_color_for

DEFAULT_OWNER = ("Priya Sharma", "priya@orbit.dev")
PEOPLE = [
    ("Alex Kim", "alex@orbit.dev"),
    ("Sam Okafor", "sam@orbit.dev"),
    ("Jordan Reyes", "jordan@orbit.dev"),
    ("Mei Lin", "mei@orbit.dev"),
]


def main() -> int:
    settings = get_settings()
    if settings.environment == "production" and not settings.dev_login:
        # Production only gets demo data in the explicit, access-code-protected demo mode.
        print("Refusing to seed demo users in production.", file=sys.stderr)
        return 1
    owner_email = normalize_email(os.environ.get("SEED_OWNER_EMAIL") or DEFAULT_OWNER[1])
    if "@" not in owner_email:
        print("SEED_OWNER_EMAIL must be an email address.", file=sys.stderr)
        return 1
    with get_sessionmaker()() as db, db.begin():
        if db.scalar(select(User.id).where(User.email == PEOPLE[0][1])):
            print(f"Demo data already exists ({PEOPLE[0][1]}). Drop the database to re-seed.")
            return 0
        owner_user = get_user_by_email(db, owner_email)
        if owner_user is None:
            name = DEFAULT_OWNER[0] if owner_email == DEFAULT_OWNER[1] else owner_email.split("@")[0]
            owner_user = User(email=owner_email, full_name=name, avatar_color=avatar_color_for(owner_email))
            db.add(owner_user)
        teammates = [User(email=email, full_name=name, avatar_color=avatar_color_for(email)) for name, email in PEOPLE]
        db.add_all(teammates)
        db.flush()
        users = [owner_user, *teammates]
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
    print(f"Owner: {owner_email}. Sign in with Microsoft as that account, or pick any demo user with DEV_LOGIN=true.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
