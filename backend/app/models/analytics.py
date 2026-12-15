"""Tables that store the outputs of the analytics / machine-learning jobs.

Results are persisted (rather than recomputed on every request) so that the
dashboard is fast, results are auditable, and Power BI can read them too.
"""
from datetime import date, datetime

from sqlalchemy import Date, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class AnalyticsRun(Base):
    __tablename__ = "analytics_run"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="RUNNING")
    duration_seconds: Mapped[float | None] = mapped_column(Float)
    summary: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    error_message: Mapped[str | None] = mapped_column(Text)


class CustomerSegment(Base):
    __tablename__ = "customer_segment"

    customer_key: Mapped[int] = mapped_column(
        ForeignKey("dim_customer.customer_key", ondelete="CASCADE"), primary_key=True
    )
    recency_days: Mapped[int] = mapped_column(Integer, nullable=False)
    frequency: Mapped[int] = mapped_column(Integer, nullable=False)
    monetary: Mapped[float] = mapped_column(Float, nullable=False)
    r_score: Mapped[int] = mapped_column(Integer, nullable=False)
    f_score: Mapped[int] = mapped_column(Integer, nullable=False)
    m_score: Mapped[int] = mapped_column(Integer, nullable=False)
    rfm_segment: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    cluster_id: Mapped[int | None] = mapped_column(Integer)
    cluster_label: Mapped[str | None] = mapped_column(String(60))
    estimated_clv: Mapped[float] = mapped_column(Float, nullable=False)
    analytics_run_id: Mapped[int | None] = mapped_column(ForeignKey("analytics_run.id", ondelete="SET NULL"))


class ForecastResult(Base):
    """Forecast (and in-sample/backtest predictions) per scope and period."""

    __tablename__ = "forecast_result"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    forecast_type: Mapped[str] = mapped_column(String(20), nullable=False)  # revenue / demand
    scope_type: Mapped[str] = mapped_column(String(20), nullable=False)  # total / region / business_unit / category
    scope_value: Mapped[str] = mapped_column(String(80), nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)  # week starting Monday
    actual: Mapped[float | None] = mapped_column(Float)
    predicted: Mapped[float | None] = mapped_column(Float)
    lower_bound: Mapped[float | None] = mapped_column(Float)
    upper_bound: Mapped[float | None] = mapped_column(Float)
    segment: Mapped[str] = mapped_column(String(10), nullable=False)  # train / test / future
    model_name: Mapped[str] = mapped_column(String(40), nullable=False)
    analytics_run_id: Mapped[int | None] = mapped_column(ForeignKey("analytics_run.id", ondelete="SET NULL"))


class ModelEvaluation(Base):
    __tablename__ = "model_evaluation"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    forecast_type: Mapped[str] = mapped_column(String(20), nullable=False)
    scope_type: Mapped[str] = mapped_column(String(20), nullable=False)
    scope_value: Mapped[str] = mapped_column(String(80), nullable=False)
    model_name: Mapped[str] = mapped_column(String(40), nullable=False)
    train_start: Mapped[date] = mapped_column(Date, nullable=False)
    train_end: Mapped[date] = mapped_column(Date, nullable=False)
    test_start: Mapped[date] = mapped_column(Date, nullable=False)
    test_end: Mapped[date] = mapped_column(Date, nullable=False)
    mae: Mapped[float] = mapped_column(Float, nullable=False)
    rmse: Mapped[float] = mapped_column(Float, nullable=False)
    mape: Mapped[float | None] = mapped_column(Float)  # NULL when actuals contain values near zero
    is_selected: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    notes: Mapped[str | None] = mapped_column(Text)
    analytics_run_id: Mapped[int | None] = mapped_column(ForeignKey("analytics_run.id", ondelete="SET NULL"))


class Anomaly(Base):
    __tablename__ = "anomaly"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    domain: Mapped[str] = mapped_column(String(20), nullable=False, index=True)  # sales / expenses / inventory
    entity: Mapped[str] = mapped_column(String(160), nullable=False)  # e.g. "West / Marketing"
    anomaly_date: Mapped[date] = mapped_column(Date, nullable=False)
    metric: Mapped[str] = mapped_column(String(60), nullable=False)
    observed_value: Mapped[float] = mapped_column(Float, nullable=False)
    expected_value: Mapped[float | None] = mapped_column(Float)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    severity: Mapped[str] = mapped_column(String(10), nullable=False)  # High / Medium / Low
    method: Mapped[str] = mapped_column(String(80), nullable=False)
    direction: Mapped[str] = mapped_column(String(10), nullable=False)  # spike / drop
    business_impact: Mapped[str] = mapped_column(Text, nullable=False)
    analytics_run_id: Mapped[int | None] = mapped_column(ForeignKey("analytics_run.id", ondelete="SET NULL"))


class Recommendation(Base):
    __tablename__ = "recommendation"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    rule_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[str] = mapped_column(String(10), nullable=False)  # High / Medium / Low
    priority_score: Mapped[float] = mapped_column(Float, nullable=False)
    suggested_action: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="OPEN")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    analytics_run_id: Mapped[int | None] = mapped_column(ForeignKey("analytics_run.id", ondelete="SET NULL"))


class ReportRun(Base):
    """Audit + timing of generated reports (used for impact measurement)."""

    __tablename__ = "report_run"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    report_type: Mapped[str] = mapped_column(String(40), nullable=False)
    output_format: Mapped[str] = mapped_column(String(10), nullable=False)
    filters: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_ms: Mapped[float] = mapped_column(Float, nullable=False)
    generated_by: Mapped[int | None] = mapped_column(ForeignKey("app_user.id", ondelete="SET NULL"))
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
