"""row level security: defense-in-depth tenant isolation

Authenticated API requests run `set_config('app.org_ids', '<uuid>,<uuid>', true)` with the caller's
organization memberships. Every tenant-owned table then only exposes (and accepts writes for) rows
of those organizations, even if a query forgets its tenant predicate. Unauthenticated/system paths
(login, migrations, background maintenance) do not set the variable and are unrestricted.

Revision ID: b7e1c2d3a4f5
Revises: 5b562405919b
Create Date: 2026-11-27
"""

from alembic import op

revision = "b7e1c2d3a4f5"
down_revision = "5b562405919b"
branch_labels = None
depends_on = None

TENANT_TABLES = [
    "organization_members", "invitations", "workspaces", "workspace_members", "teams", "team_members",
    "workflows", "issue_statuses", "workflow_transitions", "projects", "project_members", "project_updates",
    "goals", "goal_projects", "issue_types", "issue_priorities", "issue_labels", "sprints", "issues",
    "sprint_issues", "issue_comments", "issue_attachments", "issue_watchers", "issue_activity",
    "notifications", "saved_filters", "ai_proposals",
]

SCOPE = "NULLIF(current_setting('app.org_ids', true), '') IS NULL"
IN_SCOPE = "string_to_array(current_setting('app.org_ids', true), ',')::uuid[]"


def _policy(table: str, column: str, allow_null: bool = False) -> None:
    cond = f"({SCOPE} OR {column} = ANY ({IN_SCOPE})" + (f" OR {column} IS NULL)" if allow_null else ")")
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY tenant_isolation ON {table} USING {cond} WITH CHECK {cond}")


def upgrade() -> None:
    for table in TENANT_TABLES:
        _policy(table, "organization_id")
    _policy("organizations", "id")
    _policy("audit_logs", "organization_id", allow_null=True)


def downgrade() -> None:
    for table in [*TENANT_TABLES, "organizations", "audit_logs"]:
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
