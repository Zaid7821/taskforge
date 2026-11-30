# Product Research

Status: **Phase 1, revision 1** — 2026-11-27

## 1. Method and what was actually observed

The plan was to study Jira, Linear and ClickUp through their public websites,
using REA's browser tools (`capture_browser_scenario`, `inspect_web_page`,
`analyze_web_bundle`, `capture_web_screenshot`) for screenshots, DOM, accessibility
trees and public network behaviour. Ghidra was not used: none of these products
needed native binary analysis for this research.

### 1.1 Attempts and results

| # | Attempt | Tool | Result |
|---|---------|------|--------|
| 1 | `https://linear.app`, `https://www.atlassian.com/software/jira`, `https://clickup.com` from the build container | `curl` through the environment's egress proxy | **Blocked**: `CONNECT tunnel failed, response 403` (the environment's network policy doesn't allow these hosts) |
| 2 | Same three sites + 26 doc pages (`linear.app/docs/*`, `support.atlassian.com/jira-software-cloud/*`, `help.clickup.com/*`) | Web fetch tool | **Blocked**: `getaddrinfo ENOTFOUND` for every host (outside the session's allowed domains) |
| 3 | Launch a browser on `https://linear.app/` | REA `capture_browser_scenario` | **Did not start**: Chromium refuses to run as root without `--no-sandbox`; REA needs `REA_BROWSER_NO_SANDBOX=true` in its MCP environment. Even with that fixed, attempt 1 shows the host is unreachable. |

**Conclusion: no live observation of the reference products was possible in this
session.** No screenshots, DOM, or network captures were collected, so nothing in
this document is labelled "Observed".

### 1.2 How to re-run the research

1. Allow `linear.app`, `www.atlassian.com`, `support.atlassian.com`, `clickup.com`,
   `help.clickup.com` in the cloud environment's network settings.
2. Add `REA_BROWSER_NO_SANDBOX=true` to REA's MCP server environment (only needed
   when the agent runs as root in a container).
3. Use REA `capture_browser_scenario` with `capture.screenshot`, `capture.accessibility`
   and `capture.dom` on each marketing/doc page listed in §1.1, then update §3 by
   moving confirmed items from "Prior knowledge" to "Observed" with evidence IDs.

Only public, unauthenticated pages should be inspected. No login walls, paywalls or
access controls are to be bypassed, and no private data or proprietary source is
to be extracted.

## 2. Evidence labels used below

- **[PK] Prior knowledge** — widely documented public behaviour of these products
  as known to the author before this session. *Not verified here*; versions may
  have changed.
- **[A] Assumption** — inference about how something probably works.
- **[D] Design decision** — what aionos will do, regardless of the references.

Frontend observations would never establish backend implementation, and none is
claimed here.

## 3. Findings by topic

### 3.1 Navigation and information architecture
- [PK] Linear: a persistent left sidebar with workspace switcher, Inbox, My Issues,
  then teams, each expanding into Issues / Cycles / Projects / Views. A command
  menu (Cmd/Ctrl+K) reaches almost everything. Dense, keyboard-first.
- [PK] Jira: top-level product navigation plus a per-project sidebar (Backlog,
  Board, Timeline, Reports, Project settings). More configuration surface.
- [PK] ClickUp: deep hierarchy Workspace → Space → Folder → List → Task, with many
  "views" (List, Board, Calendar, Gantt) of the same list.
- [D] aionos uses a **flat, shallow hierarchy**: Organization → Workspace → Project →
  Issue. A fixed left sidebar (workspace selector, Home, My Work, Inbox, Projects,
  Teams, Issues, Goals, Reports, Settings) and a top bar (breadcrumbs, search,
  quick-create, notifications, profile). Each project has tabs: Overview, Board,
  Backlog, Sprints, Issues, Reports, Settings. Cmd/Ctrl+K opens a command palette.

### 3.2 Project creation
- [PK] Jira offers templates (Scrum / Kanban) that preconfigure board, workflow and
  issue types; project key (e.g. `PROJ`) is chosen at creation and prefixes keys.
- [PK] Linear projects are cross-team containers with lead, target date, status
  updates and health (on track / at risk / off track).
- [D] aionos: create dialog with name, key (auto-suggested, editable, uppercase 2–10
  chars), template (Scrum or Kanban), lead, dates, description. Template seeds a
  default workflow and issue types. Health is set by the lead with an update note,
  and aionos also computes a suggested health from data.

### 3.3 Issue creation and editing
- [PK] Linear: a lightweight modal (title, description, status, priority, assignee,
  labels, project, cycle) that can stay open for "create more". Inline editing of
  properties from a side panel.
- [PK] Jira: issue type is chosen first; required fields vary by type.
- [D] aionos: quick-create modal reachable from the top bar, the `C` shortcut and
  each board column. Every property is editable inline on the issue page.
  Keys are `PROJECTKEY-N`, monotonically increasing per project and never reused.

### 3.4 Kanban boards
- [PK] Columns map to statuses; Jira lets several statuses share a column and set
  min/max WIP limits (column highlights when exceeded). Cards show key, summary,
  type icon, priority, assignee avatar, points.
- [D] aionos: one column per status (ordered by workflow position), drag-and-drop
  between and within columns, optimistic UI with server-side transition validation
  (illegal moves snap back with a message). Per-column WIP limit, shown as `n / max`
  and highlighted when exceeded (soft limit, Jira-style). Filters: assignee, type,
  priority, label, text. Filters can be saved as views.

### 3.5 Sprints / cycles
- [PK] Jira Scrum: backlog with sprint containers above it; a sprint is created,
  issues are dragged in, then "Start sprint" asks for name, dates and goal.
  "Complete sprint" moves unfinished issues to the backlog or the next sprint.
  Only one active sprint per board by default.
- [PK] Linear cycles are automatic and time-boxed, with auto-rollover of unfinished
  issues.
- [D] aionos follows the Jira model (explicit planning) with one active sprint per
  project, and on completion offers "move to backlog" or "move to next planned sprint".
  Commitment (points at start) is snapshotted so velocity is honest.

### 3.6 Backlog
- [PK] Jira backlog is a ranked list; ranking is drag-to-reorder.
- [D] aionos: ranked backlog using a sortable `rank` key (fractional string ranking
  avoids renumbering), with sprint sections above it and inline point estimation.

### 3.7 Filters and search
- [PK] Jira has a basic filter UI plus JQL (`project = X AND status != Done ORDER BY
  priority DESC`); saved filters can be shared.
- [PK] Linear uses composable filter chips (field / operator / value).
- [D] aionos models filters as a **structured AST** (`{ "and": [ {field, op, value} ] }`)
  validated server-side against a field whitelist. The same AST is the target for a
  future query-language parser, so the UI chips and a text language compile to one
  representation.

### 3.8 Issue detail and activity history
- [PK] Both show a main column (title, description, sub-issues, comments/activity)
  and a property side panel. Activity merges comments and field changes.
- [D] aionos: same layout. Activity is a typed, append-only `issue_activity` log
  (field, old, new, actor, `via_ai` flag), merged with comments in one timeline.

### 3.9 Dashboards and reporting
- [PK] Jira: sprint report, burndown (remaining points per day vs. ideal), velocity
  (committed vs. completed per sprint), cumulative flow, configurable dashboards.
- [PK] Linear: project progress graph and cycle burn-up.
- [D] aionos: project overview (progress, health, distribution), sprint burndown,
  velocity, issue distribution by status/type/priority, team workload, completed
  vs. pending trend. Every chart is computed from database rows (activity history
  is the source for time series).

### 3.10 Onboarding
- [PK] Linear and ClickUp guide new users through creating a workspace, inviting
  teammates and creating a first project, and pre-populate examples.
- [D] aionos: register → create organization (+ default workspace) → optional
  "load sample project" (a real, editable project created through the same service
  layer, not a mock) → invite teammates.

## 4. Product principles derived
1. Speed over configurability by default; configurability available to admins.
2. Keyboard reachable: command palette, `C` to create, `/` to search.
3. One source of truth for business rules (backend). The UI is optimistic but the
   server validates every transition, permission and tenant boundary.
4. AI proposes, humans dispose: AI output becomes a reviewable proposal, never a
   direct write.
5. Honest analytics: charts come from recorded history, not estimates.
