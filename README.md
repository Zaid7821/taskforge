# aionos

AI-native project management for software teams: issues, Kanban boards, Scrum backlogs and
sprints, configurable workflows enforced by the server, real-time collaboration, analytics
computed from recorded history, and an AI assistant that drafts work but never changes it
without your confirmation.

Multi-tenant from the ground up: Organization → Workspace → Project → Issue, with role-based
access at every level and PostgreSQL row-level security as a second wall.

## Highlights

- **Issues** — Epic / Story / Task / Bug / Subtask with hierarchy rules, `KEY-123` identifiers
  (gap-free under concurrency), Markdown descriptions, labels, points, dates, attachments,
  watchers and a full activity history.
- **Boards** — drag and drop across statuses (keyboard accessible), WIP limits, inline create,
  filters and saved views; illegal moves are rejected by the workflow engine and revert.
- **Scrum** — ranked backlog, sprint planning, start/complete with carry-over, sprint report,
  burndown replayed from the activity log, velocity.
- **Workflow engine** — statuses with categories, transitions limited by role and conditions
  (assignee / estimate / sub-tasks done), enforced on every write path including AI.
- **Collaboration** — comments with @mentions, inbox notifications, WebSocket live updates,
  command palette (⌘K), quick create (`C`), global search.
- **Reports** — project health with explained signals, distributions, workload, created vs
  resolved, portfolio view, goals rolled up from projects.
- **AI** — natural language → epic + stories + tasks, epic breakdown, acceptance criteria,
  discussion summary, sprint summary, overdue work, health explanation, prioritisation,
  retrospectives. Generative output becomes an editable proposal; applying it is explicit,
  permission-checked at apply time, and audit-logged as AI-assisted.

## Stack

| Layer | Tech |
|---|---|
| Web | Next.js 16 (App Router), React 19, TypeScript, Tailwind v4, Radix/shadcn-style UI, TanStack Query, Zustand, dnd-kit, Recharts |
| API | FastAPI, SQLAlchemy 2, Pydantic 2, Alembic, structlog |
| Data | PostgreSQL 16 (RLS, full-text search), Redis 7 (rate limits, pub/sub) |
| AI | Provider abstraction for any OpenAI-compatible endpoint |
| Ops | Docker, Docker Compose, GitHub Actions CI |

## Run it

**One command** (needs Docker Desktop): `./run-local.sh` on macOS/Linux, or
`powershell -ExecutionPolicy Bypass -File run-local.ps1` on Windows. It generates `.env`,
asks for your Microsoft Entra app values and an optional Groq API key, builds and starts everything on http://localhost:3000.

**Docker Compose (manual)**

```bash
cp .env.example .env     # set SECRET_KEY, POSTGRES_PASSWORD and ENTRA_* (see docs/DEPLOYMENT.md §3)
docker compose up --build
```

Sign-in is **Microsoft Entra ID only** (your organization's Microsoft 365 / Teams accounts); there are
no aionos passwords. Register the app in Entra first: [docs/DEPLOYMENT.md §3](docs/DEPLOYMENT.md).

Then open http://localhost:3000, **Sign in with Microsoft** and pick **Create sample project** in
onboarding for a realistic project with three completed sprints of history.

**Local development** (PostgreSQL 16 + Redis running locally)

```bash
cd backend
cp .env.example .env                       # set SECRET_KEY, DATABASE_URL, ENTRA_*
uv sync && uv run alembic upgrade head
SEED_OWNER_EMAIL=you@yourcompany.com uv run python -m app.seed   # optional demo org you own
uv run uvicorn app.main:app --reload --port 8000
```

```bash
cd frontend
cp .env.example .env.local
npm install && npm run dev                 # http://localhost:3000
```

API docs (development): http://localhost:8000/api/docs

Enable AI generation by setting `AI_PROVIDER=groq` (or `openai`) and `AI_API_KEY`; `AI_BASE_URL` /
`AI_MODEL` are optional overrides. Analytical insights work without a model.

## Quality gates

```bash
cd backend  && uv run ruff check app tests && uv run pytest     # 47 tests on real PostgreSQL
cd frontend && npx next typegen && npx tsc --noEmit && npx eslint src && npm run build
```

CI (`.github/workflows/ci.yml`) runs the same checks plus dependency audits and image builds.

## Documentation

| Document | Contents |
|---|---|
| [docs/PRODUCT_RESEARCH.md](docs/PRODUCT_RESEARCH.md) | Research method, what could and could not be observed, design decisions |
| [docs/FEATURE_SPECIFICATION.md](docs/FEATURE_SPECIFICATION.md) | Features with acceptance criteria and current status |
| [docs/SYSTEM_ARCHITECTURE.md](docs/SYSTEM_ARCHITECTURE.md) | Architecture, tenancy, auth, workflow engine, filters, real-time, AI, security controls |
| [docs/IMPLEMENTATION_ROADMAP.md](docs/IMPLEMENTATION_ROADMAP.md) | Phases, progress log, known gaps |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Configuration, production topology, go-live checklist |

## Repository layout

```
backend/   FastAPI app (app/api, app/services, app/models), Alembic migrations, pytest suite
frontend/  Next.js app (src/app routes, src/components, src/lib)
docs/      Product and engineering documentation
```
