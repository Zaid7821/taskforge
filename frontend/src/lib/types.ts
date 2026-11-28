export type UUID = string;
export type OrgRole = "owner" | "admin" | "member" | "guest";
export type WorkspaceRole = "admin" | "member" | "viewer";
export type ProjectRole = "admin" | "member" | "viewer";
export type StatusCategory = "todo" | "in_progress" | "done";
export type IssueKind = "epic" | "story" | "task" | "bug" | "subtask";
export type Health = "on_track" | "at_risk" | "off_track";

export interface UserBrief {
  id: UUID;
  full_name: string;
  email: string;
  avatar_color: string;
}

export interface Me extends UserBrief {
  created_at: string;
}

export interface OrgSummary {
  id: UUID;
  name: string;
  slug: string;
  role: OrgRole;
}

export interface SessionInfo {
  user: Me;
  organizations: OrgSummary[];
}

export interface Workspace {
  id: UUID;
  organization_id: UUID;
  name: string;
  slug: string;
  description: string | null;
  role: WorkspaceRole;
}

export interface OrgMember {
  user: UserBrief;
  role: OrgRole;
  created_at: string;
}

export interface WorkspaceMember {
  user: UserBrief;
  role: WorkspaceRole;
}

export interface Invitation {
  id: UUID;
  email: string;
  role: OrgRole;
  workspace_id: UUID | null;
  expires_at: string;
  created_at: string;
  token?: string;
  accept_path?: string;
}

export interface Team {
  id: UUID;
  workspace_id: UUID;
  name: string;
  description: string | null;
  color: string;
  members: UserBrief[];
}

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export type ProjectTemplate = "scrum" | "kanban";
export type SprintState = "planned" | "active" | "completed";

export interface Progress {
  total: number;
  done: number;
  in_progress: number;
  total_points: number;
  done_points: number;
  percent: number;
}

export interface Project {
  id: UUID;
  workspace_id: UUID;
  key: string;
  name: string;
  description: string | null;
  icon: string;
  color: string;
  template: ProjectTemplate;
  visibility: "workspace" | "private";
  status: "active" | "archived";
  lead: UserBrief | null;
  team_id: UUID | null;
  start_date: string | null;
  target_date: string | null;
  health: Health;
  created_at: string;
  role: ProjectRole;
  progress: Progress;
}

export interface Status {
  id: UUID;
  name: string;
  category: StatusCategory;
  color: string;
  position: number;
  wip_limit: number | null;
}

export interface IssueTypeDef {
  id: UUID;
  name: string;
  kind: IssueKind;
  color: string;
  position: number;
}

export interface Priority {
  id: UUID;
  name: string;
  level: number;
  color: string;
}

export interface Label {
  id: UUID;
  name: string;
  color: string;
}

export interface Transition {
  id: UUID;
  name: string;
  from_status_id: UUID | null;
  to_status_id: UUID;
  allowed_roles: ProjectRole[];
  require_assignee: boolean;
  require_estimate: boolean;
  require_subtasks_done: boolean;
}

export interface SprintBrief {
  id: UUID;
  name: string;
  state: SprintState;
  start_date: string | null;
  end_date: string | null;
  goal: string | null;
}

export interface ProjectMember {
  user: UserBrief;
  role: ProjectRole;
  explicit: boolean;
}

export interface ProjectConfig {
  project: Project;
  role: ProjectRole;
  workflow: { id: UUID; name: string; enforce_transitions: boolean };
  statuses: Status[];
  transitions: Transition[];
  types: IssueTypeDef[];
  priorities: Priority[];
  labels: Label[];
  members: ProjectMember[];
  sprints: SprintBrief[];
}

export interface IssueSummary {
  id: UUID;
  project_id: UUID;
  key: string;
  number: number;
  summary: string;
  type_id: UUID;
  status_id: UUID;
  priority_id: UUID;
  assignee: UserBrief | null;
  labels: Label[];
  story_points: string | number | null;
  due_date: string | null;
  start_date: string | null;
  rank: string;
  parent_id: UUID | null;
  sprint_id: UUID | null;
  created_at: string;
  updated_at: string;
  resolved_at: string | null;
  created_by_ai: boolean;
  child_count: number;
  child_done_count: number;
  comment_count: number;
}

export interface Attachment {
  id: UUID;
  filename: string;
  content_type: string;
  size_bytes: number;
  uploader: UserBrief | null;
  created_at: string;
}

export interface IssueDetail extends IssueSummary {
  description: string | null;
  reporter: UserBrief | null;
  parent: { id: UUID; key: string; summary: string } | null;
  children: IssueSummary[];
  watchers: UserBrief[];
  watching: boolean;
  attachments: Attachment[];
  allowed_status_ids: UUID[];
  project_key: string;
}

export interface Activity {
  id: UUID;
  actor: UserBrief | null;
  action: string;
  field: string | null;
  old_value: string | null;
  new_value: string | null;
  via_ai: boolean;
  created_at: string;
}

export interface Board {
  columns: { status: Status; issues: IssueSummary[] }[];
  sprint: SprintBrief | null;
  truncated: boolean;
}

export interface Sprint extends SprintBrief {
  project_id: UUID;
  started_at: string | null;
  completed_at: string | null;
  committed_points: string | null;
  completed_points: string | null;
  sequence: number;
  issue_count: number;
  done_count: number;
  points: number;
  done_points: number;
}

export interface Backlog {
  sprints: { sprint: Sprint; issues: IssueSummary[] }[];
  backlog: IssueSummary[];
  epics: IssueSummary[];
}

export interface SprintReport {
  sprint: Sprint;
  completed: IssueSummary[];
  not_completed: IssueSummary[];
  added_after_start: IssueSummary[];
  removed: IssueSummary[];
}

export interface ProjectUpdatePost {
  id: UUID;
  health: Health;
  body: string;
  author: UserBrief | null;
  created_at: string;
}

export type FilterNode =
  | { op: "and" | "or"; conditions: FilterNode[] }
  | { field: string; op: string; value?: unknown };

export interface Notification {
  id: UUID;
  kind: string;
  title: string;
  body: string | null;
  actor: UserBrief | null;
  issue_id: UUID | null;
  issue_key: string | null;
  project_id: UUID | null;
  read_at: string | null;
  created_at: string;
}

export interface Comment {
  id: UUID;
  issue_id: UUID;
  author: UserBrief | null;
  body: string;
  edited: boolean;
  created_at: string;
  updated_at: string;
}

export interface HealthSignal {
  level: "good" | "warn" | "bad";
  title: string;
  detail: string;
}

export interface ProjectOverview {
  progress: Progress;
  overdue: number;
  unassigned_open: number;
  distribution: {
    status: { name: string; color: string; category: StatusCategory; count: number }[];
    type: { name: string; color: string; count: number }[];
    priority: { name: string; color: string; level: number; count: number }[];
  };
  workload: { user_id: string; name: string; avatar_color: string; open: number; open_points: number; in_progress: number; done: number }[];
  health: { current: Health; suggested: Health; score: number; signals: HealthSignal[] };
}

export interface WorkspaceOverview {
  projects: { id: UUID; key: string; name: string; color: string; health: Health; status: string; percent: number; total: number; done: number; target_date: string | null }[];
  totals: { issues: number; done: number; in_progress: number };
  my_open: number;
  my_overdue: number;
  workload: ProjectOverview["workload"];
  trend: { date: string; created: number; resolved: number; open: number }[];
}

export interface DraftIssue {
  summary: string;
  description: string;
  kind: "story" | "task" | "bug";
  priority: "urgent" | "high" | "medium" | "low" | "none";
  story_points: number | null;
  acceptance_criteria: string[];
}

export interface AIProposal {
  id: UUID;
  project_id: UUID;
  kind: "generate_tasks" | "breakdown_epic" | "acceptance_criteria";
  status: "pending" | "applied" | "rejected";
  prompt: string;
  payload: { epic?: { summary: string; description: string } | null; items?: DraftIssue[]; criteria?: string[] };
  result: { issue_keys: string[] } | null;
  source_issue_id: UUID | null;
  model: string;
  created_at: string;
}

export interface AIInsight {
  mode: "llm" | "rules";
  narrative: string;
  facts: Record<string, unknown>;
}
