import enum


class OrgRole(enum.StrEnum):
    owner = "owner"
    admin = "admin"
    member = "member"
    guest = "guest"


class WorkspaceRole(enum.StrEnum):
    admin = "admin"
    member = "member"
    viewer = "viewer"


class ProjectRole(enum.StrEnum):
    admin = "admin"
    member = "member"
    viewer = "viewer"


PROJECT_ROLE_RANK = {ProjectRole.viewer: 1, ProjectRole.member: 2, ProjectRole.admin: 3}


class ProjectTemplate(enum.StrEnum):
    scrum = "scrum"
    kanban = "kanban"


class ProjectVisibility(enum.StrEnum):
    workspace = "workspace"
    private = "private"


class ProjectHealth(enum.StrEnum):
    on_track = "on_track"
    at_risk = "at_risk"
    off_track = "off_track"


class ProjectStatus(enum.StrEnum):
    active = "active"
    archived = "archived"


class StatusCategory(enum.StrEnum):
    todo = "todo"
    in_progress = "in_progress"
    done = "done"


class IssueKind(enum.StrEnum):
    epic = "epic"
    story = "story"
    task = "task"
    bug = "bug"
    subtask = "subtask"


class SprintState(enum.StrEnum):
    planned = "planned"
    active = "active"
    completed = "completed"


class GoalStatus(enum.StrEnum):
    planned = "planned"
    in_progress = "in_progress"
    achieved = "achieved"
    missed = "missed"


class ProposalStatus(enum.StrEnum):
    pending = "pending"
    applied = "applied"
    rejected = "rejected"


class ProposalKind(enum.StrEnum):
    generate_tasks = "generate_tasks"
    breakdown_epic = "breakdown_epic"
    acceptance_criteria = "acceptance_criteria"
