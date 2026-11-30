# Feature Specification

Product name: **aionos**. Status legend: ✅ implemented and covered by tests or browser verification · 🟡 partial · ⏳ planned.
(Status column reflects the end of Phase 8.)

## A. Organizations and workspaces
| ID | Feature | Acceptance criteria | Status |
|---|---|---|---|
| A1 | Registration | Email + password (≥10 chars) + name creates a user; email unique case-insensitively; generic error on duplicate login attempts | ✅ |
| A2 | Organization creation | Creator becomes `owner`; slug unique; default priorities seeded; default workspace created | ✅ |
| A3 | Organization switching | User lists orgs they belong to; switcher in sidebar; URL carries org slug | ✅ |
| A4 | Workspaces | Org admins create workspaces; creator is workspace admin; slug unique per org | ✅ |
| A5 | Invitations | Admin invites by email + role; single-use token link valid 7 days; accept requires a logged-in user with matching email; revocable | ✅ |
| A6 | Member roles | Org owner/admin change roles; last owner cannot be demoted/removed | ✅ |
| A7 | Teams | Create team in workspace, add/remove members | ✅ |
| A8 | Workspace settings | Rename, description, members & roles | ✅ |

## B. Projects
| ID | Feature | Acceptance criteria | Status |
|---|---|---|---|
| B1 | Create project | Name, key (`^[A-Z][A-Z0-9]{1,9}$`, unique per org), template scrum/kanban, lead, dates, visibility; template seeds workflow + 5 issue types | ✅ |
| B2 | Members & permissions | Project roles admin/member/viewer; private projects visible only to members and org admins | ✅ |
| B3 | Health | Lead posts update (health + note); history kept; computed suggestion shown | ✅ |
| B4 | Progress | % of points (fallback: issue count) in `done` category | ✅ |
| B5 | Archive | Archived projects are read-only and hidden from default lists | ✅ |

## C. Issues
| ID | Feature | Acceptance criteria | Status |
|---|---|---|---|
| C1 | Types | Epic, Story, Task, Bug, Subtask (kinds); subtasks require a parent; epics can't have an epic parent | ✅ |
| C2 | Keys | `KEY-N`, unique, gap-free under concurrency, never reused | ✅ |
| C3 | Fields | summary, description (Markdown), status, priority, assignee (must be a project member), reporter, labels, due/start date, story points, parent, sprint | ✅ |
| C4 | Attachments | ≤10 MB, allowlisted types, magic-byte check, download via authorized endpoint | ✅ |
| C5 | Comments | Create/edit/delete own; Markdown; @mentions notify | ✅ |
| C6 | Activity | Every field change recorded with actor, old/new value, AI flag | ✅ |
| C7 | Watchers | Reporter and assignee auto-watch; manual watch/unwatch | ✅ |

## D. Kanban board
| ID | Feature | Acceptance criteria | Status |
|---|---|---|---|
| D1 | Columns | One per workflow status, ordered; admins add/rename/reorder/delete (delete only when empty) | ✅ |
| D2 | Drag & drop | Move across columns (server-validated transition) and reorder within (rank); illegal moves revert with message | ✅ |
| D3 | WIP limits | Per-column max; header shows `n/max`; exceeded column highlighted | ✅ |
| D4 | Cards | key, summary, type, priority, assignee avatar, points, labels, due date | ✅ |
| D5 | Quick create | Inline create at top of column | ✅ |
| D6 | Filters & saved views | Assignee/type/priority/label/text filters; save as named view | ✅ |

## E. Scrum
| ID | Feature | Acceptance criteria | Status |
|---|---|---|---|
| E1 | Backlog | Ranked list of issues not in an active/planned sprint; drag reorder; inline points | ✅ |
| E2 | Sprints | Create (name, goal, dates); add/remove issues; one active per project (DB-enforced) | ✅ |
| E3 | Start | Snapshot committed points; only admins | ✅ |
| E4 | Complete | Snapshot completed points; unfinished issues → backlog or next planned sprint | ✅ |
| E5 | Reports | Sprint report (completed / not completed / added after start), burndown, velocity | ✅ |

## F. Workflow engine
| ID | Feature | Acceptance criteria | Status |
|---|---|---|---|
| F1 | Statuses | CRUD with category, colour, order, WIP | ✅ |
| F2 | Transitions | from (or any) → to, allowed roles, conditions (assignee, estimate, subtasks done) | ✅ |
| F3 | Enforcement | Toggle; when on, every status change path is validated server-side; error explains which rule failed | ✅ |
| F4 | Issue types | Per-project CRUD (name, kind, colour) | ✅ |

## G. Collaboration
| ID | Feature | Status |
|---|---|---|
| G1 | Comments with Markdown and @mentions | ✅ |
| G2 | Notifications: assigned, mentioned, commented on watched, status changed on watched; inbox with unread count, mark read | ✅ |
| G3 | Real-time board/issue refresh over WebSockets | ✅ |
| G4 | Watchers | ✅ |

## H. Search and filters
| ID | Feature | Status |
|---|---|---|
| H1 | Global search (issues by key/full text, projects by name) scoped to readable projects | ✅ |
| H2 | Structured filter AST with and/or nesting, field whitelist | ✅ |
| H3 | Saved filters (private or shared to workspace) | ✅ |
| H4 | Sorting & pagination | ✅ |
| H5 | Text query language compiling to the AST | ⏳ (designed for) |

## I. Reports
| ID | Feature | Status |
|---|---|---|
| I1 | Project dashboard: progress, health, status/type/priority distribution | ✅ |
| I2 | Sprint burndown (ideal vs actual, from activity log) | ✅ |
| I3 | Velocity (committed vs completed per sprint) | ✅ |
| I4 | Team workload (open points/issues per assignee) | ✅ |
| I5 | Created vs resolved trend | ✅ |
| I6 | Workspace overview across projects | ✅ |

## J. AI assistant
| ID | Capability | Mode | Status |
|---|---|---|---|
| J1 | Natural language → structured tasks | LLM → proposal → confirm | ✅ |
| J2 | Epic breakdown into stories | LLM → proposal → confirm | ✅ |
| J3 | Acceptance criteria | LLM → proposal → confirm (appends to description) | ✅ |
| J4 | Discussion summary | LLM narrative over comments | ✅ |
| J5 | Sprint progress summary | deterministic facts + optional LLM narrative | ✅ |
| J6 | Overdue work | deterministic | ✅ |
| J7 | Project health explanation | deterministic facts + optional LLM narrative | ✅ |
| J8 | Prioritisation suggestions | deterministic scoring + optional LLM narrative (no writes) | ✅ |
| J9 | Retrospective summary | deterministic facts + optional LLM narrative | ✅ |

Rules: no AI write without explicit confirmation; permission check at generation
**and** at apply time; every applied change marked `via_ai` and linked to its
proposal in `audit_logs`.

## K. Non-functional
| Target | Status |
|---|---|
| p95 API latency < 200 ms for board/backlog on projects with 5k issues (indexes on `(project_id, status_id, rank)`, `(project_id, sprint_id)`) | 🟡 indexes in place; **not load-tested** yet |
| WCAG 2.1 AA contrast in both themes; keyboard operation of dialogs, menus, command palette and board (dnd-kit keyboard sensor); visible focus rings | 🟡 built on accessible primitives with labels/ARIA; **no formal audit** (axe/screen reader) yet |
| Light/dark/system themes | ✅ |
| Responsive down to phone width (drawer navigation, container-query tables) | ✅ verified at 390 px |
