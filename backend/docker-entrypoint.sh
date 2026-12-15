#!/usr/bin/env sh
# Container start-up: wait for the DB, migrate, seed (idempotent), serve.
set -e
echo "[entrypoint] waiting for PostgreSQL..."
until pg_isready -h "${POSTGRES_HOST:-db}" -p "${POSTGRES_PORT:-5432}" -q; do sleep 1; done
echo "[entrypoint] applying migrations"
alembic upgrade head
if [ "${SEED_ON_STARTUP:-true}" = "true" ]; then
  echo "[entrypoint] seeding demo data (skipped automatically if already loaded)"
  python scripts/seed.py
fi
echo "[entrypoint] starting API"
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers
