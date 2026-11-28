# Deployment Guide

## 1. Components

| Service | Image / runtime | Notes |
|---|---|---|
| `web` | `frontend/Dockerfile` → Next.js standalone server, Node 22, non-root | Serves UI; rewrites `/api/*` to `api` |
| `api` | `backend/Dockerfile` → FastAPI + Uvicorn, Python 3.13, non-root (uid 10001) | Runs `alembic upgrade head` on start (single replica default) |
| `postgres` | PostgreSQL 16 | System of record. RLS policies are part of the migrations |
| `redis` | Redis 7 | Rate-limit counters and real-time fan-out. Ephemeral; no persistence needed |

## 2. Quick start with Docker Compose

```bash
cp .env.example .env
# set SECRET_KEY (openssl rand -hex 32) and POSTGRES_PASSWORD in .env
docker compose up --build
```

Open http://localhost:3000, register, and choose **Create sample project** during onboarding.
Compose refuses to start without `SECRET_KEY` and `POSTGRES_PASSWORD`.

Building behind a TLS-intercepting corporate proxy: set `BUILD_CA_FILE=/path/to/ca.pem` in
`.env`; it is passed to the builds as a BuildKit secret (never baked into an image layer).

> **Verification note:** in the environment where Orbit was built, image builds could not be
> executed (the sandbox's network policy does not let build containers reach package
> registries). The Compose file and both Dockerfiles were validated with
> `docker compose config` and `docker build --check` (no warnings), base images were pulled,
> and the exact production runtime (`node .next/standalone/server.js` + Uvicorn + migrations)
> was run and tested end-to-end outside containers. Run the `images` job in CI (or
> `docker compose build`) on a normally networked machine before the first deployment.

## 3. Configuration

All configuration is environment-based; see `.env.example` (Compose), `backend/.env.example`
and `frontend/.env.example`.

| Variable | Default | Production guidance |
|---|---|---|
| `SECRET_KEY` | — (required) | ≥ 32 random chars; rotating it signs everyone out |
| `DATABASE_URL` | — | Use a dedicated DB role that **owns** the schema (RLS uses `FORCE`) |
| `REDIS_URL` | `redis://localhost:6379/0` | Required for >1 API replica (rate limits + WebSocket fan-out) |
| `CORS_ORIGINS` | `["http://localhost:3000"]` | Exact public web origin(s); also used for the WebSocket Origin check |
| `COOKIE_SECURE` | `true` | Keep `true` behind HTTPS |
| `EXPOSE_DOCS` | `true` (dev) | `false` in production |
| `MAX_UPLOAD_BYTES` | 10 MiB | Match your proxy's body limit |
| `UPLOAD_DIR` | `./var/uploads` | Mount a persistent volume (Compose: `uploads`) |
| `AI_PROVIDER` | `disabled` | `groq` or `openai` to enable generation |
| `AI_BASE_URL` / `AI_API_KEY` / `AI_MODEL` | per provider (groq → `llama-3.3-70b-versatile`) | Any OpenAI-compatible Chat Completions endpoint (Groq, OpenAI, gateways, vLLM, Ollama `/v1`) |
| `AI_RATE_LIMIT_PER_MINUTE` | 20 | Per-user cap on LLM calls |
| `BACKEND_URL` (web build arg) | `http://api:8000` | Internal URL of the API, resolved at build time |
| `NEXT_PUBLIC_WS_URL` (web build arg) | `ws://localhost:8000` | Public `wss://` URL of the API's WebSocket |

## 4. Production topology

```
Internet ─TLS─▶ reverse proxy (Caddy / nginx / ALB)
                 ├─ /            ▶ web:3000
                 ├─ /api/v1/ws   ▶ api:8000  (Upgrade: websocket)
                 └─ /api/*       ▶ web:3000 ▶ api:8000  (or route straight to api)
```

* Terminate TLS at the proxy, add `Strict-Transport-Security`, and set `COOKIE_SECURE=true`.
* Uvicorn runs with `--proxy-headers`; restrict `--forwarded-allow-ips` to your proxy's
  address range if the API port is reachable by anything else.
* Run more API replicas freely once Redis is configured; run migrations as a one-off release
  job (`alembic upgrade head`) and drop the migrate-on-start from the container command.
* Back up PostgreSQL (PITR recommended) and the uploads volume. Redis needs no backup.
* Upload storage is a local directory behind a small interface (`services/collab.py`); swap
  it for object storage (S3/GCS) before running multiple API hosts without shared disk.

## 5. Security checklist before going live

- [ ] Strong `SECRET_KEY` and DB password from a secret manager, not `.env` on disk.
- [ ] `COOKIE_SECURE=true`, HTTPS everywhere, HSTS at the proxy.
- [ ] `EXPOSE_DOCS=false`.
- [ ] `CORS_ORIGINS` contains only your real web origin.
- [ ] Database role is not a superuser (superusers bypass RLS even with `FORCE`).
- [ ] Logs shipped to your aggregator (JSON on stdout, request IDs in `X-Request-ID`).
- [ ] Optional: nonce-based CSP via a Next.js `proxy.ts` to drop `'unsafe-inline'` from `script-src`.
- [ ] Optional: email transport for invitations (today the admin copies a single-use link).

## 6. Local development without Docker

```bash
# PostgreSQL 16 and Redis running locally
cd backend && cp .env.example .env   # fill SECRET_KEY and DATABASE_URL
uv sync && uv run alembic upgrade head
SEED_PASSWORD='Choose-a-password-1' uv run python -m app.seed   # optional demo org
uv run uvicorn app.main:app --reload --port 8000

cd ../frontend && cp .env.example .env.local && npm install && npm run dev
```

Tests: `cd backend && uv run pytest` (needs a PostgreSQL database named in `DATABASE_URL`,
default `orbit_test`; the suite rebuilds its schema with Alembic).
