"""Small helpers for running parameterised SQL safely.

All user input reaches SQL only through bound parameters (:name), never via
string formatting, which prevents SQL injection. The only formatted parts of
queries are column names chosen from fixed whitelists.
"""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.schemas.common import FilterParams


def _convert(value):
    if isinstance(value, Decimal):
        return float(value)
    return value


def fetch_all(session: Session, sql: str, params: dict | None = None) -> list[dict]:
    result = session.execute(text(sql), params or {})
    return [{k: _convert(v) for k, v in row.items()} for row in result.mappings()]


def fetch_one(session: Session, sql: str, params: dict | None = None) -> dict:
    rows = fetch_all(session, sql, params)
    return rows[0] if rows else {}


def sales_filter(f: FilterParams, alias: str = "s", date_column: str = "sale_date",
                 include_dates: bool = True) -> tuple[str, dict]:
    """Build a WHERE clause for vw_sales_enriched (or any relation with the same columns)."""
    clauses: list[str] = ["TRUE"]
    params: dict = {}
    if include_dates and f.start_date:
        clauses.append(f"{alias}.{date_column} >= :start_date")
        params["start_date"] = f.start_date
    if include_dates and f.end_date:
        clauses.append(f"{alias}.{date_column} <= :end_date")
        params["end_date"] = f.end_date
    if f.regions:
        clauses.append(f"{alias}.region_code = ANY(:regions)")
        params["regions"] = f.regions
    if f.business_units:
        clauses.append(f"{alias}.business_unit_code = ANY(:business_units)")
        params["business_units"] = f.business_units
    if f.categories:
        clauses.append(f"{alias}.category = ANY(:categories)")
        params["categories"] = f.categories
    if f.channels:
        clauses.append(f"{alias}.channel_code = ANY(:channels)")
        params["channels"] = f.channels
    return " AND ".join(clauses), params


def data_date_bounds(session: Session) -> tuple[date | None, date | None]:
    row = fetch_one(session, """
        SELECT MIN(d.full_date) AS min_date, MAX(d.full_date) AS max_date
        FROM (SELECT MIN(date_key) AS lo, MAX(date_key) AS hi FROM fact_sales) k
        JOIN dim_date d ON d.date_key IN (k.lo, k.hi)
    """)
    return row.get("min_date"), row.get("max_date")


def iso(value):
    return value.isoformat() if isinstance(value, (date, datetime)) else value
