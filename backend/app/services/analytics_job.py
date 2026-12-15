"""Batch analytics job: segmentation, forecasting, anomaly detection, recommendations.

Runs after each successful ETL load (and on demand via POST /analytics/refresh).
Results are written to PostgreSQL tables so the API/Power BI can read them
instantly and so every result is traceable to an `analytics_run`.
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from decimal import Decimal

import numpy as np
import pandas as pd
from sqlalchemy import delete, text
from sqlalchemy.orm import Session

from app.ml import anomalies as anom
from app.ml import forecasting as fc
from app.ml import segmentation as seg
from app.models import (
    AnalyticsRun,
    Anomaly,
    CustomerSegment,
    ForecastResult,
    ModelEvaluation,
)
from app.services import recommendation_service

logger = logging.getLogger("bizintel.analytics")


def _read(session: Session, sql: str, params: dict | None = None) -> pd.DataFrame:
    result = session.execute(text(sql), params or {})
    df = pd.DataFrame(result.fetchall(), columns=list(result.keys()))
    for col in df.columns:  # PostgreSQL NUMERIC arrives as Decimal -> convert to float
        non_null = df[col].dropna()
        if df[col].dtype == object and len(non_null) and isinstance(non_null.iloc[0], Decimal):
            df[col] = df[col].astype(float)
    return df


# ---------------------------------------------------------------------------
# Segmentation
# ---------------------------------------------------------------------------

def run_segmentation(session: Session, run_id: int) -> dict:
    tx = _read(session, """
        SELECT f.customer_key, d.full_date AS sale_date, f.net_revenue, f.profit
        FROM fact_sales f JOIN dim_date d ON d.date_key = f.date_key
    """)
    if tx.empty:
        return {"customers": 0}
    ref = pd.to_datetime(tx["sale_date"]).max() + pd.Timedelta(days=1)
    rfm = seg.rfm_table(tx, ref)
    cluster, cluster_label, info = seg.kmeans_clusters(rfm)
    churn = seg.annual_churn_rate(tx, ref)
    clv = seg.estimate_clv(rfm, ref, churn)
    session.execute(delete(CustomerSegment))
    session.bulk_insert_mappings(CustomerSegment, [
        {"customer_key": int(ck), "recency_days": int(r.recency_days), "frequency": int(r.frequency),
         "monetary": float(r.monetary), "r_score": int(r.r_score), "f_score": int(r.f_score),
         "m_score": int(r.m_score), "rfm_segment": r.rfm_segment, "cluster_id": int(cluster[ck]),
         "cluster_label": cluster_label[ck], "estimated_clv": float(clv[ck]), "analytics_run_id": run_id}
        for ck, r in rfm.iterrows()
    ])
    return {"customers": len(rfm), "segments": rfm["rfm_segment"].value_counts().to_dict(),
            "kmeans": info, "annual_churn_rate": round(churn, 4)}


# ---------------------------------------------------------------------------
# Forecasting
# ---------------------------------------------------------------------------

# (forecast type, scope) pairs. Revenue is forecast in INR, demand in units.
FORECAST_SCOPES = [("revenue", "total"), ("revenue", "region"), ("revenue", "business_unit"), ("demand", "category")]


def run_forecasting(session: Session, run_id: int, test_weeks: int = 16, horizon: int = 26) -> dict:
    daily = _read(session, """
        SELECT d.full_date AS sale_date, r.region_name, b.business_unit_name, p.category,
               SUM(f.net_revenue) AS revenue, SUM(f.quantity) AS units
        FROM fact_sales f
        JOIN dim_date d          ON d.date_key = f.date_key
        JOIN dim_region r        ON r.region_key = f.region_key
        JOIN dim_business_unit b ON b.business_unit_key = f.business_unit_key
        JOIN dim_product p       ON p.product_key = f.product_key
        GROUP BY 1, 2, 3, 4
    """)
    session.execute(delete(ForecastResult))
    session.execute(delete(ModelEvaluation))
    if daily.empty:
        return {"series": 0}
    column_for = {"total": None, "region": "region_name", "business_unit": "business_unit_name", "category": "category"}
    summary = {"series": 0, "skipped": [], "selected_models": {}}
    for forecast_type, scope_type in FORECAST_SCOPES:
        value_col = "revenue" if forecast_type == "revenue" else "units"
        groups = [("All", daily)] if scope_type == "total" else list(daily.groupby(column_for[scope_type]))
        for scope_value, part in groups:
            series = fc.weekly_series(part, "sale_date", value_col)
            try:
                out = fc.evaluate_and_forecast(series, test_weeks=test_weeks, horizon=horizon)
            except ValueError as exc:
                summary["skipped"].append(f"{scope_type}={scope_value}: {exc}")
                continue
            _store_forecast(session, run_id, forecast_type, scope_type, str(scope_value), out)
            summary["series"] += 1
            summary["selected_models"][f"{forecast_type}:{scope_type}:{scope_value}"] = out.selected
    return summary


def _store_forecast(session: Session, run_id: int, forecast_type: str, scope_type: str, scope_value: str,
                    out: fc.ForecastOutput) -> None:
    series = out.series
    test_mask = series.index >= out.test_start
    rows = []
    # actuals (train + test) with the selected model's test predictions
    selected_score = next(s for s in out.scores if s.model_name == out.selected)
    test_pred = dict(zip(series.index[test_mask], selected_score.test_predictions))
    for week, actual in series.items():
        is_test = week >= out.test_start
        rows.append(dict(forecast_type=forecast_type, scope_type=scope_type, scope_value=scope_value,
                         period_start=week.date(), actual=float(actual),
                         predicted=float(test_pred[week]) if is_test else None,
                         lower_bound=None, upper_bound=None, segment="test" if is_test else "train",
                         model_name=out.selected, analytics_run_id=run_id))
    # baseline test predictions too, so the UI can compare model vs seasonal naive
    for score in out.scores:
        if score.model_name == out.selected:
            continue
        for week, pred in zip(series.index[test_mask], score.test_predictions):
            rows.append(dict(forecast_type=forecast_type, scope_type=scope_type, scope_value=scope_value,
                             period_start=week.date(), actual=None, predicted=float(pred), lower_bound=None,
                             upper_bound=None, segment="test", model_name=score.model_name,
                             analytics_run_id=run_id))
    for week, pred, lo, hi in zip(out.future_index, out.future, out.lower, out.upper):
        rows.append(dict(forecast_type=forecast_type, scope_type=scope_type, scope_value=scope_value,
                         period_start=week.date(), actual=None, predicted=float(pred), lower_bound=float(lo),
                         upper_bound=float(hi), segment="future", model_name=out.selected,
                         analytics_run_id=run_id))
    session.bulk_insert_mappings(ForecastResult, rows)
    test_index = series.index[test_mask]
    session.bulk_insert_mappings(ModelEvaluation, [
        dict(forecast_type=forecast_type, scope_type=scope_type, scope_value=scope_value,
             model_name=s.model_name, train_start=series.index[0].date(), train_end=out.train_end.date(),
             test_start=test_index[0].date(), test_end=test_index[-1].date(),
             mae=round(s.mae, 4), rmse=round(s.rmse, 4), mape=None if s.mape is None else round(s.mape, 4),
             is_selected=int(s.model_name == out.selected), notes=s.notes, analytics_run_id=run_id)
        for s in out.scores
    ])


# ---------------------------------------------------------------------------
# Anomalies
# ---------------------------------------------------------------------------

def _fmt_inr(x: float) -> str:
    return f"₹{x:,.0f}"


def run_anomaly_detection(session: Session, run_id: int) -> dict:
    session.execute(delete(Anomaly))
    found = []

    # 1. Daily company revenue
    daily = _read(session, """
        SELECT d.full_date AS sale_date, SUM(f.net_revenue) AS revenue
        FROM fact_sales f JOIN dim_date d ON d.date_key = f.date_key GROUP BY 1 ORDER BY 1
    """)
    if not daily.empty:
        s = daily.set_index(pd.to_datetime(daily["sale_date"]))["revenue"].astype(float)
        for r in anom.daily_revenue_anomalies(s).itertuples():
            spike = r.score > 0
            pct = (r.observed - r.expected) / r.expected * 100 if r.expected else 0
            impact = (f"Revenue was {_fmt_inr(r.observed)} vs a typical {_fmt_inr(r.expected)} for this weekday "
                      f"({pct:+.0f}%). ") + (
                "A spike may signal a successful promotion, a bulk order, or double-counted transactions; "
                "confirm stock availability and verify the source records." if spike else
                "A drop may signal a store/website outage, a stock-out, or missing data feeds; "
                "investigate before it affects monthly targets.")
            found.append(Anomaly(domain="sales", entity="Company daily revenue", anomaly_date=r.date,
                                 metric="Daily net revenue", observed_value=r.observed, expected_value=r.expected,
                                 score=round(r.score, 2), severity=anom.severity_from_score(r.score, 9, 6.5),
                                 method="Robust z-score (same weekday, +/-4 weeks)",
                                 direction="spike" if spike else "drop", business_impact=impact,
                                 analytics_run_id=run_id))

    # 2. Transactions (Isolation Forest)
    tx = _read(session, """
        SELECT s.transaction_id, s.sale_date, s.product_name, s.quantity, s.unit_price, p.list_price,
               s.discount_pct, s.net_revenue, s.customer_name
        FROM vw_sales_enriched s JOIN dim_product p ON p.product_code = s.product_code
    """)
    if len(tx) > 100:
        # 2a. pricing errors: robust z-score per product (Isolation Forest misses clustered errors)
        priced = anom.price_deviation_anomalies(tx)
        for r in priced.itertuples():
            ratio = r.unit_price / r.list_price
            found.append(Anomaly(
                domain="sales", entity=f"Transaction {r.transaction_id}", anomaly_date=r.sale_date,
                metric="Unit price vs list price", observed_value=float(r.unit_price), expected_value=float(r.list_price),
                score=round(float(r.score), 2), severity="High" if ratio < 0.5 else "Medium",
                method="Robust z-score of price vs product median", direction="drop" if r.score < 0 else "spike",
                business_impact=(f"{r.product_name} sold at {_fmt_inr(r.unit_price)} vs list {_fmt_inr(r.list_price)} "
                                 f"({ratio:.0%} of list) to {r.customer_name}. Possible pricing or data-entry error causing "
                                 "revenue leakage; review the POS / price master and the approval of this sale."),
                analytics_run_id=run_id))
        # 2b. other unusual transactions: Isolation Forest on quantity, price ratio and discount
        flagged = anom.transaction_anomalies(tx)
        flagged = flagged[~flagged["transaction_id"].isin(priced["transaction_id"])].head(25)
        for r in flagged.itertuples():
            found.append(Anomaly(
                domain="sales", entity=f"Transaction {r.transaction_id}", anomaly_date=r.sale_date,
                metric="Order quantity", observed_value=float(r.quantity), expected_value=None,
                score=round(float(r.score), 3), severity="Medium",
                method="Isolation Forest (quantity, price ratio, discount)", direction="spike",
                business_impact=(f"{int(r.quantity)} units of {r.product_name} in one transaction ({r.customer_name}) "
                                 f"with a {r.discount_pct:.0%} discount. Unusually large or heavily discounted orders can "
                                 "deplete stock for other customers or erode margin; confirm the order is genuine."),
                analytics_run_id=run_id))

    # 3. Expenses (region share of company spend per category)
    exp = _read(session, """
        SELECT DATE_TRUNC('month', d.full_date)::date AS month, r.region_name AS region,
               e.expense_category AS category, SUM(e.amount) AS amount
        FROM fact_expenses e JOIN dim_date d ON d.date_key = e.date_key
        JOIN dim_region r ON r.region_key = e.region_key
        GROUP BY 1, 2, 3
    """)
    if not exp.empty:
        for r in anom.expense_anomalies(exp).itertuples():
            spike = r.score > 0
            impact = (f"{r.region} {r.category} spend was {_fmt_inr(r.observed)} vs an expected {_fmt_inr(r.expected)} "
                      f"for that month ({r.ratio - 1:+.0%}; expectation adjusts for company-wide seasonality). ") + (
                "Unplanned cost increases erode operating margin; check invoices, contracts and approvals."
                if spike else "An unusual drop may indicate missing or delayed invoices (accrual risk).")
            found.append(Anomaly(domain="expenses", entity=f"{r.region} / {r.category}", anomaly_date=r.month,
                                 metric="Monthly expense", observed_value=r.observed, expected_value=r.expected,
                                 score=round(r.score, 2), severity=anom.severity_from_score(r.score, 8, 5),
                                 method="Robust z-score vs seasonally adjusted regional baseline",
                                 direction="spike" if spike else "drop", business_impact=impact,
                                 analytics_run_id=run_id))

    # 4. Inventory adjustments (Isolation Forest)
    adj = _read(session, """
        WITH ship AS (
            SELECT product_key, -SUM(quantity) / NULLIF(COUNT(DISTINCT date_key), 0)::float AS avg_weekly_shipped
            FROM fact_inventory WHERE movement_type = 'SHIPMENT' GROUP BY product_key
        )
        SELECT i.movement_id, d.full_date AS movement_date, p.product_name, i.quantity, i.unit_cost,
               COALESCE(ship.avg_weekly_shipped, 0) AS avg_weekly_shipped
        FROM fact_inventory i
        JOIN dim_date d ON d.date_key = i.date_key
        JOIN dim_product p ON p.product_key = i.product_key
        LEFT JOIN ship ON ship.product_key = i.product_key
        WHERE i.movement_type = 'ADJUSTMENT' AND i.quantity < 0
    """)
    if len(adj) > 20:
        for r in anom.inventory_adjustment_anomalies(adj).itertuples():
            impact = (f"{int(r.units_lost)} units of {r.product_name} written off ({_fmt_inr(r.value_lost)}), "
                      f"about {r.weeks_of_sales_lost:.1f} weeks of normal sales. Large write-offs point to damage, "
                      "theft or recording errors and directly reduce gross margin; audit the warehouse count.")
            found.append(Anomaly(domain="inventory", entity=f"{r.product_name} ({r.movement_id})",
                                 anomaly_date=r.movement_date, metric="Stock write-off (units)",
                                 observed_value=float(r.units_lost), expected_value=None,
                                 score=round(float(r.score), 3),
                                 severity="High" if r.value_lost > 100_000 else "Medium",
                                 method="Isolation Forest (units, value, weeks of sales)", direction="drop",
                                 business_impact=impact, analytics_run_id=run_id))
    session.add_all(found)
    counts: dict[str, int] = {}
    for a in found:
        counts[a.domain] = counts.get(a.domain, 0) + 1
    return {"anomalies": len(found), "by_domain": counts}


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------

def run_all(session: Session) -> AnalyticsRun:
    run = AnalyticsRun(status="RUNNING", summary={})
    session.add(run)
    session.commit()
    started = time.perf_counter()
    summary: dict = {}
    try:
        for step, fn in [("segmentation", run_segmentation), ("forecasting", run_forecasting),
                         ("anomalies", run_anomaly_detection)]:
            t0 = time.perf_counter()
            summary[step] = fn(session, run.id)
            summary[step]["seconds"] = round(time.perf_counter() - t0, 3)
            session.flush()
        t0 = time.perf_counter()
        summary["recommendations"] = recommendation_service.generate(session, run.id)
        summary["recommendations"]["seconds"] = round(time.perf_counter() - t0, 3)
        run.status = "SUCCESS"
    except Exception as exc:
        logger.exception("analytics_failed")
        session.rollback()
        run = session.get(AnalyticsRun, run.id)
        run.status, run.error_message = "FAILED", str(exc)[:2000]
    run.summary = _jsonable(summary)
    run.finished_at = datetime.now(timezone.utc)
    run.duration_seconds = round(time.perf_counter() - started, 3)
    session.commit()
    logger.info("analytics_finished", extra={"run_id": run.id, "status": run.status,
                                              "seconds": run.duration_seconds})
    return run


def _jsonable(obj):
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        return float(obj)
    return obj
