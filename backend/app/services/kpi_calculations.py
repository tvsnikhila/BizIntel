"""Pure KPI formulas (no database) - the single definition of each business metric.

Keeping them here makes them trivially unit-testable and guarantees the API,
reports and documentation all use the same definition.
"""
from __future__ import annotations

from datetime import date, timedelta


def safe_div(numerator: float | None, denominator: float | None) -> float | None:
    if numerator is None or not denominator:
        return None
    return numerator / denominator


def profit_margin_pct(profit: float, revenue: float) -> float | None:
    """Profit margin % = profit / net revenue x 100."""
    value = safe_div(profit, revenue)
    return None if value is None else round(value * 100, 2)


def growth_pct(current: float | None, previous: float | None) -> float | None:
    """Growth % = (current - previous) / previous x 100 (None when previous is 0/unknown)."""
    if current is None or previous is None or previous == 0:
        return None
    return round((current - previous) / abs(previous) * 100, 2)


def average_order_value(revenue: float, transactions: int) -> float | None:
    value = safe_div(revenue, transactions)
    return None if value is None else round(value, 2)


def repeat_purchase_rate_pct(repeat_customers: int, customers: int) -> float | None:
    value = safe_div(repeat_customers, customers)
    return None if value is None else round(value * 100, 2)


def retention_rate_pct(retained: int, previous_period_customers: int) -> float | None:
    value = safe_div(retained, previous_period_customers)
    return None if value is None else round(value * 100, 2)


def inventory_turnover(cogs: float, average_inventory_value: float) -> float | None:
    value = safe_div(cogs, average_inventory_value)
    return None if value is None else round(value, 2)


def previous_period(start: date, end: date) -> tuple[date, date]:
    """The equal-length period immediately before [start, end].

    If the selection is whole calendar year(s) or month(s), the comparison
    uses the same calendar span one period earlier (e.g. 2025 vs 2024).
    """
    if start.month == 1 and start.day == 1 and end.month == 12 and end.day == 31:
        years = end.year - start.year + 1
        return date(start.year - years, 1, 1), date(end.year - years, 12, 31)
    length = (end - start).days + 1
    prev_end = start - timedelta(days=1)
    return prev_end - timedelta(days=length - 1), prev_end
