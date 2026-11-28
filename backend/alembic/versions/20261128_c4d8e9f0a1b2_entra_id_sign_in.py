"""entra id sign-in: users are identified by their Entra object ID; passwords are removed

Existing users keep their rows (memberships, issues, history). The first time each one signs in with
Microsoft, the account is linked by email and `entra_object_id` is filled in.

Revision ID: c4d8e9f0a1b2
Revises: b7e1c2d3a4f5
Create Date: 2026-11-28
"""

import sqlalchemy as sa

from alembic import op

revision = "c4d8e9f0a1b2"
down_revision = "b7e1c2d3a4f5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("entra_object_id", sa.String(length=64), nullable=True))
    op.create_unique_constraint(op.f("uq_users_entra_object_id"), "users", ["entra_object_id"])
    op.drop_column("users", "password_hash")


def downgrade() -> None:
    # Passwords cannot be restored; "!" is not a valid hash, so password sign-in stays impossible.
    op.add_column(
        "users",
        sa.Column("password_hash", sa.String(length=255), nullable=False, server_default="!"),
    )
    op.alter_column("users", "password_hash", server_default=None)
    op.drop_constraint(op.f("uq_users_entra_object_id"), "users", type_="unique")
    op.drop_column("users", "entra_object_id")
