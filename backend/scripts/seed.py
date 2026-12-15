"""Seed a fresh database for local demonstration.

Steps (each is idempotent - safe to run repeatedly):
  1. create demo users from SEED_* environment variables
  2. generate the synthetic dataset if data/raw is empty
  3. register raw files and run the ETL pipeline (only if the warehouse is empty)
  4. run analytics (segmentation, forecasts, anomalies, recommendations)

Usage:  python scripts/seed.py [--force-analytics]
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import func, select  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.core.logging_config import configure_logging  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.etl.pipeline import run_pending  # noqa: E402
from app.models import AnalyticsRun, FactSales  # noqa: E402
from app.services import analytics_job, user_service  # noqa: E402
from scripts.generate_data import generate  # noqa: E402
from scripts.run_etl import register_directory  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--force-analytics", action="store_true")
    args = parser.parse_args()
    configure_logging("WARNING")
    settings = get_settings()

    with SessionLocal() as db:
        demo_users = [
            (settings.seed_admin_email, settings.seed_admin_password, "Asha Admin", "admin"),
            (settings.seed_analyst_email, settings.seed_analyst_password, "Arjun Analyst", "analyst"),
            (settings.seed_manager_email, settings.seed_manager_password, "Meera Manager", "manager"),
        ]
        for email, password, name, role in demo_users:
            if not password:
                print(f"[seed] SEED password for {role} not set - skipping user {email}")
                continue
            _, created = user_service.ensure_user(db, email, password, name, role)
            print(f"[seed] user {email} ({role}) {'created' if created else 'already exists'}")

        raw = settings.raw_dir
        if not raw.exists() or not any(raw.glob("sales*.csv")):
            print(f"[seed] generating synthetic data into {raw} (seed={settings.data_seed})")
            generate(raw, seed=settings.data_seed)

        loaded = db.scalar(select(func.count()).select_from(FactSales)) or 0
        if loaded == 0:
            register_directory(db, raw)
            run = run_pending(db, trigger="seed")
            print(f"[seed] ETL run {run.id}: {run.status}, loaded {run.rows_loaded:,} rows in {run.duration_seconds}s")
        else:
            print(f"[seed] warehouse already has {loaded:,} sales rows - skipping ETL")

        has_analytics = db.scalar(select(func.count()).select_from(AnalyticsRun)
                                  .where(AnalyticsRun.status == "SUCCESS")) or 0
        if args.force_analytics or not has_analytics:
            a = analytics_job.run_all(db)
            print(f"[seed] analytics run {a.id}: {a.status} in {a.duration_seconds}s")
        print("[seed] done")


if __name__ == "__main__":
    main()
