# System Architecture

## 1. Overview

```
Browser ──HTTPS──▶ Next.js (App Router, :3000)
                     │  /api/*  rewrite (same-origin, cookies first-party)
                     ▼
                 FastAPI (:8000) ──▶ PostgreSQL 16 (system of record)
                     │      │
                     │      └──────▶ Redis (rate limits, pub/sub fan-out)
                     │
Browser ◀──WebSocket (ticket auth)── FastAPI /api/v1/ws
                     │
                     └──▶ LLM provider (OpenAI-compatible HTTP, optional)
```

* **Frontend** — Next.js 16, React 19, TypeScript, Tailwind v4, shadcn-style
  components on Radix primitives, TanStack Query for server state, Zustand for
  client-only UI state (command palette, quick-create, board filters), dnd-kit,
  Recharts.
* **Backend** — FastAPI, SQLAlchemy 2.x (sync engine, executed in FastAPI's thread
  pool), Pydantic v2, Alembic. Modular monolith: one deployable, strict module
  boundaries.
* **Data** — PostgreSQL is the single source of truth. Redis holds only
  reconstructible state (rate-limit counters, pub/sub). Losing Redis degrades
  real-time fan-out and rate limiting to per-process; it never loses data.

A modular monolith is chosen deliberately: the domain is highly relational
(issues ↔ sprints ↔ workflows ↔ permissions) and transactional. Microservices
would add distributed-transaction problems with no scaling benefit at this stage.
Module boundaries make a later split possible.

## 2. Backend layout

```
backend/app/
  main.py               app factory, middleware, routers, exception handlers
  core/                 config, db, security (hashing, JWT), logging, errors,
                        rate limiting, CSRF, pagination, ranking
  models/               SQLAlchemy models (one file per aggregate)
  schemas/              Pydantic request/response contracts
  services/             business logic (the only place rules live)
     access.py          tenant + role resolution (every request goes through it)
     workflow.py        transition validation engine
     issues.py, sprints.py, projects.py, ...
     filters.py         structured filter AST → SQL compiler
     analytics.py       burndown, velocity, workload, health
     ai/                provider abstraction, prompts, proposals
  api/v1/               thin routers: parse → call service → serialize
  realtime/             WebSocket hub + Redis pub/sub bridge
  seed.py               sample organization through the service layer
alembic/                migrations
tests/                  pytest suite against a real PostgreSQL database
```

Rules:
1. Routers contain no business logic and no queries beyond loading by id.
2. Services receive an `Actor` (user + resolved memberships) and enforce access
   themselves, so CLI/seed/AI callers get the same checks as HTTP.
3. All writes in a request happen in one transaction; activity, notifications and audit
   rows commit atomically with the change they describe. The session dependency uses
   FastAPI's `scope="function"`, so the commit happens **before** the response is sent and
   a failed commit is reported to the client instead of being silently lost. Real-time
   events are buffered on the session and published only from an `after_commit` hook.
4. Writes that must survive an error response (refresh-token family revocation on reuse)
   run in their own short transaction.

## 3. Multi-tenancy and isolation

Hierarchy: **Organization → Workspace → Project → Issue**.

* Every tenant-owned table has `organization_id NOT NULL` with an index.
* Child rows use composite foreign keys `(parent_id, organization_id) →
  parent(id, organization_id)` on the critical edges (workspace→org, project→workspace,
  issue→project, sprint→project, status→workflow), so the database itself rejects
  a row that points across tenants.
* All entity lookups go through `services/access.py`, which loads the entity,
  resolves the caller's effective role **from the entity's organization**, and
  raises 404 (not 403) for entities in organizations the caller doesn't belong to,
  so IDs from other tenants are indistinguishable from nonexistent ones.
* List queries are always built from a scoped parent (`project.id`, `workspace.id`)
  that has already passed the access check. There is no "list all issues" query
  without a tenant predicate.
* **Defense in depth — PostgreSQL row-level security** (migration `b7e1c2d3a4f5`): every
  tenant table (plus `organizations` and `audit_logs`) has `ENABLE` + `FORCE ROW LEVEL
  SECURITY` and a `tenant_isolation` policy for both reads (`USING`) and writes (`WITH
  CHECK`). Each authenticated request runs `set_config('app.org_ids', <caller's org ids>,
  true)` in `get_access`, so even a query that forgets its tenant predicate cannot read or
  write another organization's rows. Paths that never set the variable (login, migrations,
  seed, new-organization creation) are unrestricted by design. `tests/test_rls.py` runs
  deliberately unfiltered queries to prove it.

## 4. Roles and permissions

| Level | Roles | Notes |
|---|---|---|
| Organization | owner, admin, member, guest | owner/admin manage members, workspaces, billing-like settings; admins are implicit admins everywhere in the org |
| Workspace | admin, member, viewer | membership required to see a workspace (org admins implicit) |
| Project | admin, member, viewer | `visibility = workspace`: workspace members get member (viewers get viewer); `private`: explicit project members only |

Effective project role = max(explicit project role, role derived from workspace
membership if visibility allows, admin if org owner/admin). Guests only ever get
explicit project roles.

Capabilities: `viewer` reads; `member` creates/edits issues, comments, moves cards,
plans sprints; `admin` manages project settings, members, workflow, sprints
start/complete, deletes issues.

## 5. Authentication

* **Sign-in is Microsoft Entra ID only** (OpenID Connect authorization-code flow with PKCE, single
  tenant). `GET /api/v1/auth/entra/login` redirects to the tenant's authorize endpoint and keeps
  `state`, `nonce` and the PKCE verifier in a signed, 10-minute `HttpOnly` cookie scoped to
  `/api/v1/auth/entra`. `GET /api/v1/auth/entra/callback` checks `state`, redeems the code with the
  client secret + verifier, and validates the ID token (RS256 via the tenant JWKS, `iss`, `aud`, `tid`,
  `exp`, `nonce`). Users are keyed by the Entra `oid` (`users.entra_object_id`); name and email are
  refreshed on each sign-in. There are no aionos passwords. On success aionos issues its own session below.
* **Access token**: JWT (HS256, 15 min), claims `sub`, `iat`, `exp`, `jti`, `type`.
  Stored in an `HttpOnly; Secure; SameSite=Lax` cookie.
* **Refresh token**: opaque 256-bit random value, only its SHA-256 stored
  (`refresh_tokens`), 14-day lifetime, `HttpOnly` cookie scoped to
  `/api/v1/auth`. **Rotation**: each refresh issues a new token in the same family
  and marks the old one used. Presenting an already-used token revokes the whole
  family (theft detection).
* **CSRF**: double-submit token. A non-HttpOnly `orbit_csrf` cookie is mirrored into
  `X-CSRF-Token` on every unsafe request; the server compares in constant time.
  Combined with SameSite=Lax cookies.
* **Rate limiting**: Redis fixed-window counters per IP + identifier on auth
  endpoints (Entra login/callback, refresh), per user on AI endpoints, plus a global
  per-IP ceiling. In-memory fallback when Redis is unavailable.
* **WebSockets**: browser requests a 60-second single-purpose ticket
  (`POST /api/v1/realtime/ticket`, JWT `type=ws`) and connects with it; the
  server re-checks project access on every subscribe.

## 6. Domain model (summary)

See `backend/app/models` for the authoritative definitions and
`backend/alembic/versions` for the DDL.

| Area | Tables |
|---|---|
| Identity | users, refresh_tokens |
| Tenancy | organizations, organization_members, invitations, workspaces, workspace_members, teams, team_members |
| Projects | projects, project_members, project_updates, goals, goal_projects |
| Configuration | workflows, issue_statuses, workflow_transitions, issue_types, issue_priorities, issue_labels |
| Issues | issues, issue_label_links, issue_comments, issue_attachments, issue_watchers, issue_activity |
| Planning | sprints, sprint_issues |
| Collaboration | notifications, saved_filters |
| Governance | audit_logs, ai_proposals |

Key decisions:
* **Issue keys**: `projects.issue_counter` incremented with `UPDATE … RETURNING`
  inside the creating transaction (row lock), giving gap-free, never-reused numbers
  under concurrency. `issues.key` is denormalized and unique per organization.
* **Ranking**: lexicographic fractional ranks (`rank` string, base-62 midpoint),
  so reordering touches one row.
* **Status categories**: every status belongs to `todo | in_progress | done`.
  Analytics, burndown and "resolved" logic depend on category, never on names.
* **Sprint membership**: `issues.sprint_id` is the current sprint (fast board
  queries); `sprint_issues` keeps history (added/removed timestamps, added after
  start, outcome), which drives scope-change and carry-over reporting.
* **Activity**: append-only `issue_activity` with typed field changes and a
  `meta` JSON column (status changes record category transitions). Burndown is
  replayed from this log.
* **Search**: generated `tsvector` column on issues (summary weight A, description
  weight B) with a GIN index; key prefix match for `PROJ-12`-style queries.

## 7. Workflow engine

* A project has one workflow (seeded from template); a workflow owns ordered
  statuses (each with category, colour, WIP limit) and transitions.
* `workflows.enforce_transitions = false` → any status → any status (default for
  new projects; matches Kanban expectations).
* When enforced, a move is legal iff a transition exists with `from_status_id`
  equal to the current status or NULL ("from any"), its `allowed_roles` contains
  the actor's effective project role, and its conditions hold:
  `require_assignee`, `require_estimate`, `require_subtasks_done`.
* Validation happens in `services/workflow.py` on **every** status change path:
  issue update API, board drag, bulk edits and AI-applied proposals.
* `GET /issues/{id}/transitions` returns the legal targets so the UI can grey out
  illegal drop targets, but the UI is never trusted.

## 8. Filters and search

Filters are a JSON AST:

```json
{"op": "and", "conditions": [
  {"field": "status_category", "op": "in", "value": ["todo", "in_progress"]},
  {"field": "assignee", "op": "eq", "value": "me"},
  {"op": "or", "conditions": [
     {"field": "priority", "op": "gte", "value": 3},
     {"field": "label", "op": "in", "value": ["<label-uuid>"]}]}]}
```

The compiler (`services/filters.py`) checks each field against a whitelist that
maps field → column/expression + allowed operators + value type, builds
SQLAlchemy expressions (always bound parameters, never string SQL), limits
nesting depth (5) and condition count (50). Sorting uses a whitelisted field
list. Pagination is cursor-free offset/limit (max 100) for simplicity; keyset
pagination is a planned optimisation for very large projects. A Jira-style text
query language can be added later as a parser that emits this same AST.

## 8b. Frontend

* All authenticated pages are client components using TanStack Query; Next.js
  `cacheComponents`/partial prefetching are **disabled** because pre-rendering an auth-gated
  shell gives no benefit and would force Suspense boundaries around every time-reading hook.
* `/api/*` is rewritten to FastAPI so cookies stay first-party; the browser opens the
  WebSocket directly (`NEXT_PUBLIC_WS_URL`) because the rewrite does not proxy upgrades.
* Server state lives in the query cache; Zustand only holds UI state (command palette,
  quick-create, AI panel, mobile nav). Drag-and-drop is optimistic and reverts to server
  truth on rejection.
* Design tokens are CSS variables (OKLCH) with light/dark sets; components are
  shadcn-style wrappers over Radix primitives. Two-series charts use the validated
  categorical pair from the data-viz palette; identity charts reuse status/type colours
  and always carry text labels.

## 9. Real-time

`realtime/hub.py` keeps local WebSocket subscriptions per project channel. After a
transaction commits, services publish `{type, project_id, issue_id, ...}` to
Redis channel `orbit:project:<id>`; every API instance relays to its local
subscribers. Clients treat events as **invalidation hints** and refetch through
REST via TanStack Query, so events never carry data the recipient couldn't fetch.

## 10. AI architecture

```
UI ──▶ /api/v1/ai/* ──▶ AIService ──▶ ContextBuilder (permission-scoped reads)
                            │                 │
                            │                 ▼
                            │          LLMProvider (interface)
                            │            ├─ OpenAICompatibleProvider (httpx)
                            │            └─ (tests) FakeProvider
                            ▼
                     ai_proposals (pending) ──user confirms──▶ IssueService
                                                             (same rules, via_ai=true,
                                                              audit_logs.ai_proposal_id)
```

* **Read-only analyses** (sprint summary, overdue detection, health explanation,
  prioritisation, retrospective, discussion summary) build their facts with
  deterministic SQL in `analytics.py`. When an LLM is configured it writes the
  narrative from those facts; without one, aionos returns the deterministic
  report, labelled as such. Numbers always come from the database, never the model.
* **Generative actions** (natural language → tasks, epic breakdown, acceptance
  criteria) require a configured provider. Output is validated against Pydantic
  schemas, then stored as an `ai_proposal` in `pending` state. **Nothing is
  written to issues until the user confirms**, optionally after editing; applying
  goes through the normal issue service, so workflow, permission and tenant rules
  apply unchanged. Every applied change is tagged `via_ai` in activity and audit.
* **Permission scoping**: context is assembled only from entities the caller can
  read (via `access.py`); proposals are bound to the requesting user and project;
  applying re-checks permissions at apply time.
* **Prompt-injection hygiene**: issue text is passed as quoted data in the user
  message, the model has no tools and cannot act; its output is schema-validated
  and only ever becomes a proposal.
* **LangGraph** is not used: every current flow is a single structured call over
  pre-computed context, so a graph runtime would add a dependency without
  benefit. The provider/service split leaves room for it if multi-step agents
  (e.g. iterative backlog grooming with tool calls) are added.
* **RAG** is not used: context is selected precisely by SQL (an epic and its
  children, a sprint's issues, one discussion) instead of similarity search.

## 11. Observability, errors, config

* `structlog` JSON logs with request id (`X-Request-ID`), user id, org id, latency.
* Uniform error envelope `{"error": {"code", "message", "details"}}`; unexpected
  exceptions are logged with stack traces and returned as a generic 500.
* Configuration via environment (`pydantic-settings`); `.env.example` documents
  every variable; startup fails fast if `SECRET_KEY` is missing or weak in
  production mode.
* OpenAPI docs at `/api/docs` (disabled in production unless `EXPOSE_DOCS=true`).

## 12. Security controls (checklist)

| Threat | Control |
|---|---|
| SQL injection | SQLAlchemy bound parameters only; filter AST whitelist |
| XSS | React escaping; Markdown rendered without raw HTML; CSP headers; attachments served as downloads with `nosniff` |
| CSRF | SameSite=Lax + double-submit token on unsafe methods |
| Credential stuffing | No local passwords: Microsoft Entra ID (tenant MFA / Conditional Access apply), rate limits |
| Token theft | Short access tokens, refresh rotation with reuse detection, logout revokes family |
| Cross-tenant access | access service, composite FKs, 404 masking, tests per endpoint family; RLS (Phase 8) |
| Malicious uploads | size cap enforced while reading, extension allowlist, server-assigned content type, magic-byte checks, UTF-8 check for text, sanitized filenames, random storage keys, path-containment check on download, `Content-Disposition: attachment` + `CSP: sandbox`, no SVG/HTML |
| Cross-tenant query bugs | PostgreSQL RLS pinned per request (see §3) |
| Clickjacking / content sniffing | `X-Frame-Options: DENY`, `frame-ancestors 'none'`, `nosniff` on API and web |
| AI misuse | proposals require confirmation, permission re-check on apply, audit trail, per-user rate limit |
| Secrets | env only, `.env.example` without values, no secrets in logs |
