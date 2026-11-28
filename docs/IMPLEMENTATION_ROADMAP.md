# Implementation Roadmap

Each phase ends with: tests green, lint clean, docs updated, progress report.
The **Progress log** at the bottom records what was actually delivered.

| Phase | Scope | Exit criteria |
|---|---|---|
| 1 | Repository inspection, product research, architecture, schema + initial migration | Docs written; `alembic upgrade head` succeeds on PostgreSQL |
| 2 | Backend scaffold (config, logging, errors, DB session), auth (Argon2id, JWT cookies, refresh rotation, CSRF, rate limits), orgs/workspaces/teams/invitations/roles; frontend scaffold, design tokens, UI kit, app shell (sidebar, top bar, theme), auth & onboarding pages | Register → create org → land in workspace works end-to-end; auth + tenancy tests pass |
| 3 | Projects (templates, members, health), issues (keys, fields, hierarchy, labels), issue detail page, Kanban board with dnd-kit, WIP, quick create, board filters | Create project → create issues → drag across board persists; cross-tenant tests pass |
| 4 | Sprints & backlog (rank, planning, start/complete), workflow engine (statuses, transitions, role rules, conditions), project settings UI | Illegal transitions rejected by API; sprint lifecycle tests pass |
| 5 | Comments, mentions, watchers, attachments, notifications/inbox, WebSocket real-time, filter AST, saved filters, global search + command palette | Mention creates notification; second browser sees board update; filter compiler tests pass |
| 6 | Analytics service + Reports UI (burndown, velocity, distribution, workload, trend, health), project overview & Home dashboard | Charts render from DB data; analytics unit tests with fixed timelines pass |
| 7 | AI provider abstraction, proposals with confirm/reject, generation + summaries + insights, AI panel UI, audit trail | Proposal never mutates issues before confirm; apply path enforces permissions; tests with fake provider pass |
| 8 | Security review (headers, RLS defense-in-depth, upload hardening, dependency audit), performance pass, test expansion, Dockerfiles + Compose, deployment guide, final report | `docker compose up` brings the stack up; full suite green |

## Risks and mitigations
| Risk | Mitigation |
|---|---|
| Reference sites unreachable from the build environment | Research recorded with honest evidence labels; re-run steps documented in PRODUCT_RESEARCH §1.2 |
| No LLM credentials in the build environment | Provider abstraction + fake provider in tests; deterministic analytics work without an LLM |
| Build containers cannot reach package registries in the build environment | Dockerfiles/Compose validated statically (`docker compose config`, `docker build --check`); production runtime exercised outside containers; CI builds the images |
| Scope size | Strict phase gates; shared service layer avoids duplicate logic between UI, AI and seed paths |

## Progress log

| Phase | Status | Delivered | Verified by |
|---|---|---|---|
| 1 | ✅ | Research (with honest evidence labels — reference sites unreachable from the build environment), architecture, spec, roadmap, 32-table schema with composite tenant FKs | `alembic upgrade head` |
| 2 | ✅ | Argon2id auth, JWT access cookie, rotating refresh tokens with reuse detection, CSRF double-submit, rate limits; orgs/workspaces/teams/invites/roles; design tokens, UI kit, app shell, onboarding | `test_auth.py`, `test_tenancy.py`, browser run |
| 3 | ✅ | Projects + templates, issues (concurrency-safe keys, hierarchy rules, activity), issue detail, Kanban (dnd-kit, WIP, quick add, filters, saved views) | `test_issues.py`, browser drag-and-drop |
| 4 | ✅ | Backlog ranking, sprint lifecycle (commitment snapshot, carry-over, scope change), workflow engine (statuses, transitions, role rules, conditions) enforced server-side | `test_planning.py` |
| 5 | ✅ | Comments, @mentions (no leak to outsiders), watchers, hardened attachments, inbox, WebSocket fan-out (Redis), filter AST compiler, saved filters, global search, command palette | `test_collab.py`, two-session browser test |
| 6 | ✅ | Burndown replayed from activity log, velocity, distributions, workload, created/resolved trend, rule-based health, workspace dashboard, goals | `test_analytics.py`, visual QA |
| 7 | ✅ | Provider abstraction (OpenAI-compatible), proposals with edit/confirm/reject, epic breakdown, acceptance criteria, discussion summary, sprint summary, overdue, health explanation, prioritisation, retrospective; audit trail | `test_ai.py` (fake provider), browser run against a local OpenAI-compatible stub |
| 8 | ✅* | Ruff (incl. bandit rules) clean, npm/pip audits clean, PostgreSQL RLS defense-in-depth, CSP + security headers, Dockerfiles + Compose, CI workflow, seed CLI, deployment guide | `test_rls.py`, CSP-enabled production build re-tested in browser |

\* Container images were validated statically but not built inside the build environment
(network policy); see DEPLOYMENT.md §2.

### Known gaps / next steps
1. Text query language (Jira-style) compiling to the existing filter AST.
2. Load testing against the 5k-issue latency target; keyset pagination for very large lists.
3. Formal accessibility audit (axe + screen reader pass).
4. Email delivery for invitations and notification digests.
5. Object storage backend for attachments; virus scanning hook.
6. Nonce-based CSP; SSO (OIDC/SAML) for enterprise sign-in.
7. Re-run product research once the reference sites are reachable (PRODUCT_RESEARCH §1.2).
