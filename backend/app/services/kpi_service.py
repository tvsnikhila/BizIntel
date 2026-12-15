"""Executive KPIs, alerts and filter options."""
from __future__ import annotations

from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Anomaly, Recommendation
from app.repositories import inventory_repository, sales_repository
from app.repositories.base import data_date_bounds, fetch_all
from app.schemas.common import FilterParams
from app.services import kpi_calculations as k


def resolve_period(session: Session, f: FilterParams) -> tuple[date | None, date | None]:
    lo, hi = data_date_bounds(session)
    return f.start_date or lo, f.end_date or hi


def kpi_summary(session: Session, f: FilterParams) -> dict:
    lo, _hi = data_date_bounds(session)
    start, end = resolve_period(session, f)
    current = sales_repository.totals(session, f.model_copy(update={"start_date": start, "end_date": end}))
    prev_start = prev_end = None
    previous = None
    if start and end:
        prev_start, prev_end = k.previous_period(start, end)
        if lo and prev_end >= lo:
            previous = sales_repository.totals(session, f.model_copy(update={"start_date": prev_start,
                                                                              "end_date": prev_end}))
            if not previous.get("transactions"):
                previous = None
    revenue, profit = float(current["revenue"]), float(current["profit"])
    return {
        "period_start": start, "period_end": end,
        "comparison_start": prev_start if previous else None, "comparison_end": prev_end if previous else None,
        "total_revenue": round(revenue, 2), "total_profit": round(profit, 2),
        "profit_margin_pct": k.profit_margin_pct(profit, revenue),
        "sales_growth_pct": k.growth_pct(revenue, float(previous["revenue"])) if previous else None,
        "profit_growth_pct": k.growth_pct(profit, float(previous["profit"])) if previous else None,
        "total_customers": int(current["customers"]), "total_transactions": int(current["transactions"]),
        "avg_order_value": k.average_order_value(revenue, int(current["transactions"])),
        "units_sold": int(current["units"]),
        "previous_revenue": round(float(previous["revenue"]), 2) if previous else None,
    }


def alerts(session: Session, f: FilterParams, limit: int = 8) -> list[dict]:
    out: list[dict] = []
    summary = kpi_summary(session, f)
    if summary["sales_growth_pct"] is not None and summary["sales_growth_pct"] < 0:
        out.append({"severity": "High", "category": "Sales",
                    "title": f"Revenue down {summary['sales_growth_pct']:.1f}% vs previous period",
                    "detail": f"₹{summary['total_revenue']:,.0f} vs ₹{summary['previous_revenue']:,.0f}",
                    "link": "/sales"})
    inv = inventory_repository.summary(session, f)
    if inv.get("out_of_stock") or inv.get("high_stockout_risk"):
        out.append({"severity": "High" if inv.get("out_of_stock") else "Medium", "category": "Inventory",
                    "title": f"{inv['out_of_stock']} products out of stock, {inv['high_stockout_risk']} at high stock-out risk",
                    "detail": "Stock cover is shorter than supplier lead time.", "link": "/inventory"})
    recs = session.scalars(
        select(Recommendation).where(Recommendation.priority == "High", Recommendation.status == "OPEN")
        .order_by(Recommendation.priority_score.desc()).limit(4)
    ).all()
    for r in recs:
        out.append({"severity": "High", "category": r.category, "title": r.title,
                    "detail": r.suggested_action, "link": "/recommendations"})
    high_anoms = session.scalar(select(func.count()).select_from(Anomaly).where(Anomaly.severity == "High")) or 0
    if high_anoms:
        out.append({"severity": "Medium", "category": "Anomalies",
                    "title": f"{high_anoms} high-severity anomalies detected",
                    "detail": "Unusual sales, expense or inventory patterns need review.", "link": "/forecasting"})
    return out[:limit]


def filter_options(session: Session) -> dict:
    lo, hi = data_date_bounds(session)
    default_start = date(hi.year, 1, 1) if hi else None
    return {
        "regions": fetch_all(session, "SELECT region_code AS code, region_name AS name FROM dim_region ORDER BY region_name"),
        "business_units": fetch_all(session, "SELECT business_unit_code AS code, business_unit_name AS name "
                                             "FROM dim_business_unit ORDER BY business_unit_name"),
        "categories": [r["category"] for r in fetch_all(session, "SELECT DISTINCT category FROM dim_product ORDER BY 1")],
        "channels": fetch_all(session, "SELECT channel_code AS code, channel_name AS name FROM dim_sales_channel ORDER BY channel_name"),
        "min_date": lo, "max_date": hi, "default_start_date": default_start, "default_end_date": hi,
    }
