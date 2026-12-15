"""Shared test fixtures.

Integration tests run against a REAL PostgreSQL database (TEST_DATABASE_URL),
because the warehouse relies on PostgreSQL features (views, window functions,
ON CONFLICT, JSONB, advisory locks). The schema is built with the real Alembic
migrations, then a small reproducible synthetic dataset is pushed through the
real ETL pipeline and analytics job once per test session.
"""
import os
import tempfile
from pathlib import Path

import pytest

TEST_DB = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg2://bizintel:bizintel_dev@localhost:5432/bizintel_test")
_DATA_DIR = Path(tempfile.mkdtemp(prefix="bizintel_test_"))
os.environ["DATABASE_URL"] = TEST_DB
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-not-for-production-123456")
os.environ["DATA_DIR"] = str(_DATA_DIR)
os.environ["ETL_SCHEDULE_MINUTES"] = "0"
os.environ["LOG_LEVEL"] = "WARNING"

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.database import SessionLocal, engine  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
PASSWORDS = {"admin": "Admin@Test123", "analyst": "Analyst@Test123", "manager": "Manager@Test123"}


def _reset_schema():
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    command.upgrade(cfg, "head")


@pytest.fixture(scope="session")
def raw_dir():
    return _DATA_DIR / "raw"


@pytest.fixture(scope="session")
def seeded(raw_dir):
    """Build schema, generate a small dataset, run ETL + analytics once."""
    from app.etl.pipeline import run_pending
    from app.services import analytics_job, user_service
    from scripts.generate_data import generate
    from scripts.run_etl import register_directory

    _reset_schema()
    truth = generate(raw_dir, seed=7, n_transactions=20000, n_products=120, n_customers=2500).truth
    with SessionLocal() as db:
        for role, pwd in PASSWORDS.items():
            user_service.ensure_user(db, f"{role}@test.local", pwd, f"Test {role.title()}", role)
        register_directory(db, raw_dir)
        etl_run = run_pending(db, trigger="test")
        analytics_run = analytics_job.run_all(db)
        yield {"truth": truth, "etl_run_id": etl_run.id, "etl_status": etl_run.status,
               "analytics_status": analytics_run.status, "analytics_summary": analytics_run.summary}


@pytest.fixture()
def db(seeded):
    with SessionLocal() as session:
        yield session


@pytest.fixture(scope="session")
def client(seeded):
    from app.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def tokens(client):
    out = {}
    for role, pwd in PASSWORDS.items():
        r = client.post("/api/v1/auth/login", data={"username": f"{role}@test.local", "password": pwd})
        assert r.status_code == 200, r.text
        out[role] = r.json()["access_token"]
    return out


@pytest.fixture(scope="session")
def auth(tokens):
    return {role: {"Authorization": f"Bearer {t}"} for role, t in tokens.items()}
