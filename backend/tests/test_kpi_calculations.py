"""Unit tests for KPI formulas - the single source of truth for business metrics."""
from datetime import date

import pytest

from app.services import kpi_calculations as k


def test_profit_margin():
    assert k.profit_margin_pct(25, 200) == 12.5
    assert k.profit_margin_pct(10, 0) is None


@pytest.mark.parametrize("cur,prev,expected", [(110, 100, 10.0), (90, 100, -10.0), (100, 0, None), (100, None, None),
                                                (-50, -100, 50.0)])
def test_growth_pct(cur, prev, expected):
    assert k.growth_pct(cur, prev) == expected


def test_average_order_value_and_rates():
    assert k.average_order_value(1000, 4) == 250.0
    assert k.average_order_value(1000, 0) is None
    assert k.repeat_purchase_rate_pct(30, 120) == 25.0
    assert k.retention_rate_pct(45, 90) == 50.0
    assert k.inventory_turnover(1200, 300) == 4.0


def test_previous_period_same_length():
    assert k.previous_period(date(2025, 3, 1), date(2025, 3, 31)) == (date(2025, 1, 29), date(2025, 2, 28))


def test_previous_period_calendar_year():
    assert k.previous_period(date(2025, 1, 1), date(2025, 12, 31)) == (date(2024, 1, 1), date(2024, 12, 31))
    assert k.previous_period(date(2024, 1, 1), date(2025, 12, 31)) == (date(2022, 1, 1), date(2023, 12, 31))
