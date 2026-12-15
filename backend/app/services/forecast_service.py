"""Read stored forecasts / evaluations and shape them for charts."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models import AnalyticsRun, ForecastResult, ModelEvaluation
from app.repositories.base import fetch_all

BASELINE = "seasonal_naive"


def available_scopes(session: Session) -> list[dict]:
    return fetch_all(session, """
        SELECT forecast_type, scope_type, scope_value, MAX(model_name) FILTER (WHERE segment = 'future') AS selected_model
        FROM forecast_result GROUP BY 1, 2, 3 ORDER BY 1 DESC, 2 DESC, 3
    """)


def get_forecast(session: Session, forecast_type: str, scope_type: str, scope_value: str) -> dict:
    rows = session.scalars(
        select(ForecastResult).where(ForecastResult.forecast_type == forecast_type,
                                     ForecastResult.scope_type == scope_type,
                                     ForecastResult.scope_value == scope_value)
        .order_by(ForecastResult.period_start)
    ).all()
    if not rows:
        raise NotFoundError(f"No forecast stored for {forecast_type}/{scope_type}/{scope_value}. "
                            "Run the analytics refresh first.")
    selected = next((r.model_name for r in rows if r.segment == "future"), None)
    points: dict = {}
    for r in rows:
        p = points.setdefault(r.period_start, {"period_start": r.period_start, "actual": None, "predicted": None,
                                               "baseline_predicted": None, "lower_bound": None,
                                               "upper_bound": None, "segment": r.segment})
        if r.actual is not None:
            p["actual"] = r.actual
        if r.model_name == selected and r.predicted is not None:
            p["predicted"], p["lower_bound"], p["upper_bound"] = r.predicted, r.lower_bound, r.upper_bound
        if r.model_name == BASELINE and r.segment == "test":
            p["baseline_predicted"] = r.predicted
    evaluations = session.scalars(
        select(ModelEvaluation).where(ModelEvaluation.forecast_type == forecast_type,
                                      ModelEvaluation.scope_type == scope_type,
                                      ModelEvaluation.scope_value == scope_value)
        .order_by(ModelEvaluation.mae)
    ).all()
    future = [p for p in points.values() if p["segment"] == "future"]
    next_13 = sum(p["predicted"] or 0 for p in future[:13]) if future else None
    run = session.scalar(select(AnalyticsRun).where(AnalyticsRun.status == "SUCCESS")
                         .order_by(AnalyticsRun.id.desc()).limit(1))
    return {
        "forecast_type": forecast_type, "scope_type": scope_type, "scope_value": scope_value,
        "selected_model": selected, "unit": "INR" if forecast_type == "revenue" else "units",
        "points": list(points.values()), "evaluations": evaluations, "next_period_total": next_13,
        "generated_at": run.finished_at if run else None,
    }


def all_evaluations(session: Session) -> list[ModelEvaluation]:
    return session.scalars(select(ModelEvaluation).order_by(ModelEvaluation.forecast_type, ModelEvaluation.scope_type,
                                                            ModelEvaluation.scope_value, ModelEvaluation.mae)).all()


def accuracy_summary(session: Session) -> list[dict]:
    """Selected model vs seasonal-naive baseline for every series (MAE improvement %)."""
    return fetch_all(session, """
        WITH sel AS (SELECT * FROM model_evaluation WHERE is_selected = 1),
             base AS (SELECT * FROM model_evaluation WHERE model_name = 'seasonal_naive')
        SELECT sel.forecast_type, sel.scope_type, sel.scope_value, sel.model_name AS selected_model,
               sel.mae, sel.rmse, sel.mape, base.mae AS baseline_mae, base.mape AS baseline_mape,
               ROUND((100.0 * (base.mae - sel.mae) / NULLIF(base.mae, 0))::numeric, 2) AS mae_improvement_pct
        FROM sel JOIN base USING (forecast_type, scope_type, scope_value)
        ORDER BY sel.forecast_type DESC, sel.scope_type DESC, sel.scope_value
    """)
