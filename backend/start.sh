#!/bin/sh
# Container entrypoint: migrate, optionally load demo data, then serve.
# Single-replica default. For multiple replicas run `alembic upgrade head` as a release job instead.
set -e
alembic upgrade head
if [ "${SEED_ON_START:-false}" = "true" ]; then
  # Idempotent: skips when the demo data exists. Only allowed outside production or in DEV_LOGIN demo mode.
  python -m app.seed || echo "seed skipped or failed; continuing"
fi
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --forwarded-allow-ips='*' --workers "${WEB_CONCURRENCY:-2}"
