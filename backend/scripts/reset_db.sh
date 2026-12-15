#!/usr/bin/env bash
# Drop every table/view in the configured database and re-apply migrations.
# DANGER: deletes all data. Intended for local development only.
set -euo pipefail
cd "$(dirname "$0")/.."
python - <<'PY'
from sqlalchemy import text
from app.database import engine
with engine.begin() as conn:
    conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
print("schema dropped")
PY
alembic upgrade head
