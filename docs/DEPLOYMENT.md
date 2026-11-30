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
# set SECRET_KEY (openssl rand -hex 32), POSTGRES_PASSWORD and ENTRA_* (section 3) in .env
docker compose up --build
```

Open http://localhost:3000, **Sign in with Microsoft**, and choose **Create sample project** during
onboarding. Compose refuses to start without `SECRET_KEY`, `POSTGRES_PASSWORD` and the `ENTRA_*` values.

Building behind a TLS-intercepting corporate proxy: set `BUILD_CA_FILE=/path/to/ca.pem` in
`.env`; it is passed to the builds as a BuildKit secret (never baked into an image layer).

> **Verification note:** in the environment where Orbit was built, image builds could not be
> executed (the sandbox's network policy does not let build containers reach package
> registries). The Compose file and both Dockerfiles were validated with
> `docker compose config` and `docker build --check` (no warnings), base images were pulled,
> and the exact production runtime (`node .next/standalone/server.js` + Uvicorn + migrations)
> was run and tested end-to-end outside containers. Run the `images` job in CI (or
> `docker compose build`) on a normally networked machine before the first deployment.


## 3. Microsoft Entra ID sign-in (required)

Orbit has no passwords: everyone signs in with their Microsoft work account (the same one used for
Teams / Microsoft 365). Only accounts in **your** directory can sign in (single-tenant).

1. **Entra admin center → Identity → Applications → App registrations → New registration.**
   * Name: `Orbit`. Supported account types: **Accounts in this organizational directory only**.
   * Redirect URI: platform **Web**, value `<PUBLIC_WEB_URL>/api/v1/auth/entra/callback`, e.g.
     `http://localhost:3000/api/v1/auth/entra/callback` locally and
     `https://orbit.yourcompany.com/api/v1/auth/entra/callback` in production (add both if needed).
2. From the app's **Overview** copy **Directory (tenant) ID** → `ENTRA_TENANT_ID` and
   **Application (client) ID** → `ENTRA_CLIENT_ID`.
3. **Certificates & secrets → New client secret.** Copy the secret's **Value** (not its ID) →
   `ENTRA_CLIENT_SECRET`. Note its expiry date; sign-in fails with `invalid_client` in the API logs
   once it expires, so rotate it before then.
4. No API permissions are needed beyond the default `User.Read`; Orbit only requests `openid profile email`.
5. Optional, recommended: to allow only specific people or groups, open **Enterprise applications →
   Orbit → Properties**, set **Assignment required?** to **Yes**, then add users/groups under
   **Users and groups**. Unassigned users are turned away by Microsoft before reaching Orbit.
6. Set `PUBLIC_WEB_URL` to the exact browser origin (scheme + host + port). In production also set
   `COOKIE_SECURE=true` (HTTPS).

How accounts work:

* The first sign-in creates the Orbit user from the token (`oid`, name, `email` or UPN). After that the
  user is matched by their Entra **object ID**, and name/email are refreshed from Entra on every sign-in.
* Users that existed before Entra was enabled are linked automatically on their first Microsoft sign-in
  when the email matches.
* New users land on onboarding (create an organization) or accept an invitation sent to their work email.
* Disabling a user in Entra blocks their next Microsoft sign-in, but a browser that is already signed in
  keeps its Orbit session (refreshed every 15 minutes, up to 14 days). To cut access immediately, also set
  `is_active = false` on the user in Orbit; their next refresh then fails.

## Hosted deployment: Render (backend) + Vercel (frontend)

The API needs WebSockets, a persistent disk for attachments and a long-running process, so it runs
on Render; Vercel hosts only the Next.js app and forwards `/api/*` to Render (same-origin cookies).

1. **Render → New → Blueprint →** this repo. `render.yaml` creates `taskforge-api` (Docker,
   `backend/`), `taskforge-db` (PostgreSQL 16) and `taskforge-redis`. When asked, fill in:
   * `PUBLIC_WEB_URL` = your Vercel URL, e.g. `https://taskforge.vercel.app`
   * `CORS_ORIGINS` = `["https://taskforge.vercel.app"]`
   * `ENTRA_TENANT_ID`, `ENTRA_CLIENT_ID`, `ENTRA_CLIENT_SECRET`: leave empty while in demo mode (below)
   * `AI_API_KEY` (Groq key)

   Migrations run automatically on start. Check `https://taskforge-api.onrender.com/api/health`.
2. **Vercel → Import project →** this repo, **"Import single project" for `frontend`** (not the
   grouped "Services" option). Environment variables (read at build time; redeploy after changes):
   * `BACKEND_URL` = `https://taskforge-api.onrender.com`
   * `NEXT_PUBLIC_WS_URL` = `wss://taskforge-api.onrender.com`
3. **Entra app registration:** add redirect URI `https://taskforge.vercel.app/api/v1/auth/entra/callback`.
4. Use one fixed Vercel domain. Preview deployments get other URLs, where Microsoft sign-in fails
   because the redirect URI and `CORS_ORIGINS` don't match.

**Temporary demo mode** (the blueprint's default until Entra is set up): `DEV_LOGIN=true` plus a
Render-generated `DEMO_ACCESS_CODE` (taskforge-api → Environment). The login page asks for that code and
then lets you pick any demo user; the demo data is loaded automatically on first start. Anyone with the
code can act as any user, so share it carefully. To switch to Microsoft sign-in: set the `ENTRA_*`
values, delete `DEV_LOGIN` and `DEMO_ACCESS_CODE`, and remove `dockerCommand` from `render.yaml`.

Free-plan limits: the API sleeps after 15 minutes idle (first request then takes ~1 minute), the free
database expires after 30 days, and the free service has no disk, so attachments are lost on restart.
Switch the API to `starter` with the `disk` block in `render.yaml`, and the database to a paid plan,
before real use.

## 4. Configuration

All configuration is environment-based; see `.env.example` (Compose), `backend/.env.example`
and `frontend/.env.example`.

| Variable | Default | Production guidance |
|---|---|---|
| `SECRET_KEY` | — (required) | ≥ 32 random chars; rotating it signs everyone out |
| `DATABASE_URL` | — | Use a dedicated DB role that **owns** the schema (RLS uses `FORCE`) |
| `ENTRA_TENANT_ID` | — (required) | Directory (tenant) ID GUID; `common`/`organizations` are rejected |
| `ENTRA_CLIENT_ID` | — (required) | Application (client) ID of the Orbit app registration |
| `ENTRA_CLIENT_SECRET` | — (required) | Client secret **value**; keep in a secret manager and rotate before expiry |
| `PUBLIC_WEB_URL` | `http://localhost:3000` | Exact browser origin; redirect URI = `<PUBLIC_WEB_URL>/api/v1/auth/entra/callback` |
| `REDIS_URL` | `redis://localhost:6379/0` | Required for >1 API replica (rate limits + WebSocket fan-out) |
| `CORS_ORIGINS` | `["http://localhost:3000"]` | Exact public web origin(s); also used for the WebSocket Origin check |
| `COOKIE_SECURE` | `true` | Keep `true` behind HTTPS |
| `EXPOSE_DOCS` | `true` (dev) | `false` in production |
| `MAX_UPLOAD_BYTES` | 10 MiB | Match your proxy's body limit |
| `UPLOAD_DIR` | `./var/uploads` | Mount a persistent volume (Compose: `uploads`) |
| `AI_PROVIDER` | `disabled` | `groq` or `openai` to enable generation |
| `AI_BASE_URL` / `AI_API_KEY` / `AI_MODEL` | per provider (groq → `openai/gpt-oss-120b`) | Any OpenAI-compatible Chat Completions endpoint (Groq, OpenAI, gateways, vLLM, Ollama `/v1`) |
| `AI_RATE_LIMIT_PER_MINUTE` | 20 | Per-user cap on LLM calls |
| `BACKEND_URL` (web build arg) | `http://api:8000` | Internal URL of the API, resolved at build time |
| `NEXT_PUBLIC_WS_URL` (web build arg) | `ws://localhost:8000` | Public `wss://` URL of the API's WebSocket |

## 5. Production topology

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

## 6. Security checklist before going live

- [ ] Strong `SECRET_KEY` and DB password from a secret manager, not `.env` on disk.
- [ ] `COOKIE_SECURE=true`, HTTPS everywhere, HSTS at the proxy.
- [ ] `EXPOSE_DOCS=false`.
- [ ] `CORS_ORIGINS` contains only your real web origin.
- [ ] Database role is not a superuser (superusers bypass RLS even with `FORCE`).
- [ ] Logs shipped to your aggregator (JSON on stdout, request IDs in `X-Request-ID`).
- [ ] Optional: nonce-based CSP via a Next.js `proxy.ts` to drop `'unsafe-inline'` from `script-src`.
- [ ] Optional: email transport for invitations (today the admin copies a single-use link).

## 7. Local development without Docker

```bash
# PostgreSQL 16 and Redis running locally
cd backend && cp .env.example .env   # fill SECRET_KEY and DATABASE_URL
uv sync && uv run alembic upgrade head
SEED_OWNER_EMAIL=you@yourcompany.com uv run python -m app.seed   # optional demo org
uv run uvicorn app.main:app --reload --port 8000

cd ../frontend && cp .env.example .env.local && npm install && npm run dev
```

Tests: `cd backend && uv run pytest` (needs a PostgreSQL database named in `DATABASE_URL`,
default `orbit_test`; the suite rebuilds its schema with Alembic).
