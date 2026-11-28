"""Tenant isolation and role resolution.

Every service resolves entities through ``Access``. An entity in an organization the
actor does not belong to (or a project they cannot see) raises ``NotFound`` so that
foreign IDs are indistinguishable from nonexistent ones. Insufficient role on a
visible entity raises ``Forbidden``.
"""

import uuid
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import Forbidden, NotFound
from app.models import (
    Issue,
    OrganizationMember,
    Project,
    ProjectMember,
    Sprint,
    User,
    Workspace,
    WorkspaceMember,
)
from app.models.enums import (
    PROJECT_ROLE_RANK,
    OrgRole,
    ProjectRole,
    ProjectVisibility,
    WorkspaceRole,
)

ORG_RANK = {OrgRole.guest: 0, OrgRole.member: 1, OrgRole.admin: 2, OrgRole.owner: 3}
WS_RANK = {WorkspaceRole.viewer: 1, WorkspaceRole.member: 2, WorkspaceRole.admin: 3}
WS_TO_PROJECT = {
    WorkspaceRole.viewer: ProjectRole.viewer,
    WorkspaceRole.member: ProjectRole.member,
    WorkspaceRole.admin: ProjectRole.admin,
}


@dataclass
class Actor:
    user: User
    ip_address: str | None = None
    via_ai: bool = False
    ai_proposal_id: uuid.UUID | None = None

    @property
    def id(self) -> uuid.UUID:
        return self.user.id


@dataclass
class Access:
    db: Session
    actor: Actor
    _org_roles: dict[uuid.UUID, OrgRole | None] = field(default_factory=dict)
    _ws_roles: dict[uuid.UUID, WorkspaceRole | None] = field(default_factory=dict)
    _project_roles: dict[uuid.UUID, ProjectRole | None] = field(default_factory=dict)

    # ------------------------------------------------------------------ organization
    def org_role(self, org_id: uuid.UUID) -> OrgRole | None:
        if org_id not in self._org_roles:
            self._org_roles[org_id] = self.db.scalar(
                select(OrganizationMember.role).where(
                    OrganizationMember.organization_id == org_id,
                    OrganizationMember.user_id == self.actor.id,
                )
            )
        return self._org_roles[org_id]

    def require_org(self, org_id: uuid.UUID, min_role: OrgRole = OrgRole.guest) -> OrgRole:
        role = self.org_role(org_id)
        if role is None:
            raise NotFound("Organization not found")
        if ORG_RANK[role] < ORG_RANK[min_role]:
            raise Forbidden("You need a higher organization role for this action")
        return role

    def is_org_admin(self, org_id: uuid.UUID) -> bool:
        role = self.org_role(org_id)
        return role is not None and ORG_RANK[role] >= ORG_RANK[OrgRole.admin]

    # ------------------------------------------------------------------ workspace
    def workspace_role(self, ws: Workspace) -> WorkspaceRole | None:
        if ws.id not in self._ws_roles:
            if self.is_org_admin(ws.organization_id):
                role: WorkspaceRole | None = WorkspaceRole.admin
            else:
                role = self.db.scalar(
                    select(WorkspaceMember.role).where(
                        WorkspaceMember.workspace_id == ws.id, WorkspaceMember.user_id == self.actor.id
                    )
                )
            self._ws_roles[ws.id] = role
        return self._ws_roles[ws.id]

    def require_workspace(self, workspace_id: uuid.UUID, min_role: WorkspaceRole = WorkspaceRole.viewer) -> Workspace:
        ws = self.db.get(Workspace, workspace_id)
        if ws is None or self.org_role(ws.organization_id) is None:
            raise NotFound("Workspace not found")
        role = self.workspace_role(ws)
        if role is None:
            raise NotFound("Workspace not found")
        if WS_RANK[role] < WS_RANK[min_role]:
            raise Forbidden("You need a higher workspace role for this action")
        return ws

    # ------------------------------------------------------------------ project
    def project_role(self, project: Project) -> ProjectRole | None:
        if project.id in self._project_roles:
            return self._project_roles[project.id]
        org_role = self.org_role(project.organization_id)
        role: ProjectRole | None = None
        if org_role is not None:
            if ORG_RANK[org_role] >= ORG_RANK[OrgRole.admin]:
                role = ProjectRole.admin
            else:
                explicit = self.db.scalar(
                    select(ProjectMember.role).where(
                        ProjectMember.project_id == project.id, ProjectMember.user_id == self.actor.id
                    )
                )
                derived: ProjectRole | None = None
                if project.visibility == ProjectVisibility.workspace and org_role != OrgRole.guest:
                    ws = self.db.get(Workspace, project.workspace_id)
                    ws_role = self.workspace_role(ws) if ws else None
                    derived = WS_TO_PROJECT[ws_role] if ws_role else None
                candidates = [r for r in (explicit, derived) if r is not None]
                role = max(candidates, key=lambda r: PROJECT_ROLE_RANK[r]) if candidates else None
        self._project_roles[project.id] = role
        return role

    def check_project(self, project: Project, min_role: ProjectRole = ProjectRole.viewer) -> ProjectRole:
        role = self.project_role(project)
        if role is None:
            raise NotFound("Project not found")
        if PROJECT_ROLE_RANK[role] < PROJECT_ROLE_RANK[min_role]:
            raise Forbidden(f"This action requires the project {min_role.value} role")
        return role

    def require_project(self, project_id: uuid.UUID, min_role: ProjectRole = ProjectRole.viewer) -> Project:
        project = self.db.get(Project, project_id)
        if project is None:
            raise NotFound("Project not found")
        self.check_project(project, min_role)
        return project

    def require_issue(
        self, issue_id: uuid.UUID, min_role: ProjectRole = ProjectRole.viewer, *, for_update: bool = False
    ) -> tuple[Issue, Project]:
        issue = self.db.get(Issue, issue_id, with_for_update={"of": Issue} if for_update else None)
        if issue is None:
            raise NotFound("Issue not found")
        project = self.db.get(Project, issue.project_id)
        if project is None:
            raise NotFound("Issue not found")
        self.check_project(project, min_role)
        return issue, project

    def require_sprint(
        self, sprint_id: uuid.UUID, min_role: ProjectRole = ProjectRole.viewer
    ) -> tuple[Sprint, Project]:
        sprint = self.db.get(Sprint, sprint_id)
        if sprint is None:
            raise NotFound("Sprint not found")
        project = self.require_project_by_obj(sprint.project_id, min_role)
        return sprint, project

    def require_project_by_obj(self, project_id: uuid.UUID, min_role: ProjectRole) -> Project:
        try:
            return self.require_project(project_id, min_role)
        except NotFound as exc:
            raise NotFound("Not found") from exc

    def readable_project_ids(self, workspace_id: uuid.UUID) -> list[uuid.UUID]:
        """IDs of projects in a workspace the actor can read (used for search and dashboards)."""
        projects = self.db.scalars(select(Project).where(Project.workspace_id == workspace_id)).all()
        return [p.id for p in projects if self.project_role(p) is not None]
