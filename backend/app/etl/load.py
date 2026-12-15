"""Load step: write cleaned records into PostgreSQL.

* Dimensions are UPSERTED (INSERT ... ON CONFLICT DO UPDATE) - Slowly Changing
  Dimension type 1: the latest attributes win.
* Facts are INSERT-ONLY. Rows whose business key already exists are skipped,
  which makes loading *incremental* and *idempotent* (re-running never
  duplicates data). ON CONFLICT DO NOTHING is kept as a final safety net.
"""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd
from sqlalchemy import Table, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.database import Base
from app.models import DimDate

CHUNK_SIZE = 5000


def _clean_value(v):
    if v is None or v is pd.NA or v is pd.NaT:
        return None
    if isinstance(v, float) and np.isnan(v):
        return None
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, np.floating):
        return float(v)
    if isinstance(v, np.bool_):
        return bool(v)
    return v


def to_records(df: pd.DataFrame) -> list[dict]:
    cols = [c for c in df.columns if not c.startswith("_")]
    return [{c: _clean_value(v) for c, v in zip(cols, row)} for row in df[cols].itertuples(index=False, name=None)]


def ensure_date_dimension(session: Session, start: date, end: date) -> int:
    """Insert any missing calendar days between start and end (inclusive)."""
    existing = set(
        session.scalars(select(DimDate.full_date).where(DimDate.full_date.between(start, end))).all()
    )
    rows = []
    d = start
    while d <= end:
        if d not in existing:
            rows.append({
                "date_key": int(d.strftime("%Y%m%d")), "full_date": d, "year": d.year,
                "quarter": (d.month - 1) // 3 + 1, "month": d.month, "month_name": d.strftime("%B"),
                "year_month": d.strftime("%Y-%m"), "week_of_year": int(d.isocalendar()[1]),
                "day_of_month": d.day, "day_of_week": d.isoweekday(), "day_name": d.strftime("%A"),
                "is_weekend": d.isoweekday() >= 6,
            })
        d += timedelta(days=1)
    if rows:
        session.execute(insert(DimDate).on_conflict_do_nothing(index_elements=["date_key"]), rows)
    return len(rows)


def load_records(session: Session, table_name: str, key_column: str, records: list[dict],
                 upsert: bool, run_id: int | None) -> tuple[int, int]:
    """Return (rows_inserted_or_updated, rows_skipped_because_they_already_exist)."""
    if not records:
        return 0, 0
    table: Table = Base.metadata.tables[table_name]
    has_run_id = "etl_run_id" in table.c
    loaded, skipped = 0, 0
    for start in range(0, len(records), CHUNK_SIZE):
        chunk = records[start:start + CHUNK_SIZE]
        if has_run_id:
            for r in chunk:
                r["etl_run_id"] = run_id
        if upsert:
            stmt = insert(table)
            update_cols = {c: stmt.excluded[c] for c in chunk[0] if c != key_column}
            session.execute(stmt.on_conflict_do_update(index_elements=[key_column], set_=update_cols), chunk)
            loaded += len(chunk)
            continue
        keys = [r[key_column] for r in chunk]
        existing = set(session.scalars(select(table.c[key_column]).where(table.c[key_column].in_(keys))).all())
        new_rows = [r for r in chunk if r[key_column] not in existing]
        skipped += len(chunk) - len(new_rows)
        if new_rows:
            session.execute(insert(table).on_conflict_do_nothing(index_elements=[key_column]), new_rows)
            loaded += len(new_rows)
    return loaded, skipped
