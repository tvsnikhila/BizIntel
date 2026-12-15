"""Response models for analytics endpoints (they also document the API in Swagger)."""
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class KpiSummary(BaseModel):
    period_start: date | None
    period_end: date | None
    comparison_start: date | None
    comparison_end: date | None
    total_revenue: float
    total_profit: float
    profit_margin_pct: float | None
    sales_growth_pct: float | None
    profit_growth_pct: float | None
    total_customers: int
    total_transactions: int
    avg_order_value: float | None
    units_sold: int
    previous_revenue: float | None


class TrendPoint(BaseModel):
    period: date
    revenue: float
    profit: float
    units: int
    transactions: int
    margin_pct: float | None


class BreakdownRow(BaseModel):
    name: str | None
    code: str | None
    revenue: float
    profit: float
    units: int
    transactions: int
    customers: int
    margin_pct: float | None
    share_pct: float | None


class GrowthRow(BaseModel):
    month: date
    revenue: float
    profit: float
    prev_month_revenue: float | None
    prev_year_revenue: float | None
    mom_growth_pct: float | None
    yoy_growth_pct: float | None


class YearRow(BaseModel):
    year: int
    revenue: float
    profit: float
    transactions: int
    yoy_growth_pct: float | None


class ProductPerformance(BaseModel):
    product_code: str
    product_name: str
    category: str
    business_unit_name: str
    revenue: float
    profit: float
    units: int
    transactions: int
    revenue_last_90d: float
    revenue_prev_90d: float
    margin_pct: float | None
    revenue_change_pct: float | None
    revenue_rank: int


class Alert(BaseModel):
    severity: str
    category: str
    title: str
    detail: str
    link: str | None = None


class FilterOptions(BaseModel):
    regions: list[dict[str, str]]
    business_units: list[dict[str, str]]
    categories: list[str]
    channels: list[dict[str, str]]
    min_date: date | None
    max_date: date | None
    default_start_date: date | None
    default_end_date: date | None


class RecommendationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    rule_code: str
    category: str
    title: str
    description: str
    priority: str
    priority_score: float
    suggested_action: str
    evidence: list[dict[str, Any]]
    status: str
    created_at: datetime


class RecommendationStatusUpdate(BaseModel):
    status: str  # OPEN / ACKNOWLEDGED / IN_PROGRESS / DONE / DISMISSED


class AnomalyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    domain: str
    entity: str
    anomaly_date: date
    metric: str
    observed_value: float
    expected_value: float | None
    score: float
    severity: str
    method: str
    direction: str
    business_impact: str


class ForecastPoint(BaseModel):
    period_start: date
    actual: float | None
    predicted: float | None
    baseline_predicted: float | None
    lower_bound: float | None
    upper_bound: float | None
    segment: str


class ModelEvaluationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    forecast_type: str
    scope_type: str
    scope_value: str
    model_name: str
    train_start: date
    train_end: date
    test_start: date
    test_end: date
    mae: float
    rmse: float
    mape: float | None
    is_selected: int
    notes: str | None


class ForecastResponse(BaseModel):
    forecast_type: str
    scope_type: str
    scope_value: str
    selected_model: str | None
    unit: str
    points: list[ForecastPoint]
    evaluations: list[ModelEvaluationOut]
    next_period_total: float | None
    generated_at: datetime | None
