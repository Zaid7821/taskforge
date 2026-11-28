#!/usr/bin/env bash
# Orbit one-command local launcher (macOS / Linux). Requires Docker Desktop (or Docker Engine + Compose).
set -euo pipefail
cd "$(dirname "$0")"

command -v docker >/dev/null || { echo "Docker is not installed: https://docs.docker.com/get-docker/"; exit 1; }
docker info >/dev/null 2>&1 || { echo "Docker is installed but not running. Start Docker Desktop and retry."; exit 1; }

if [ ! -f .env ]; then
  rand() { LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c "$1"; }
  cp .env.example .env
  sed -i.bak "s|^SECRET_KEY=.*|SECRET_KEY=$(rand 64)|; s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$(rand 32)|" .env
  read -r -s -p "Groq API key for AI features (press Enter to skip): " key; echo
  if [ -n "$key" ]; then
    sed -i.bak "s|^AI_PROVIDER=.*|AI_PROVIDER=groq|; s|^AI_API_KEY=.*|AI_API_KEY=${key}|" .env
  fi
  rm -f .env.bak
  echo "Created .env (secrets generated locally; keep this file private)."
fi

echo "Building and starting Orbit… first run takes a few minutes."
docker compose up --build -d
echo
echo "Waiting for the web app…"
for _ in $(seq 1 90); do
  if curl -fs http://localhost:3000/login >/dev/null 2>&1; then
    echo "Orbit is running → http://localhost:3000"
    echo "Create an account, then choose 'Create sample project' in onboarding."
    echo "Logs: docker compose logs -f    Stop: docker compose down"
    exit 0
  fi
  sleep 2
done
echo "Still starting up. Check: docker compose ps && docker compose logs api web"
