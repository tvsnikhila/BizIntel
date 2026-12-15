"""Unit tests for pure cleaning helpers (no database)."""
from datetime import date

import numpy as np
import pandas as pd
import pytest

from app.etl import cleaning as c


@pytest.mark.parametrize("raw,expected", [
    ("2024-03-05", date(2024, 3, 5)),
    ("05/03/2024", date(2024, 3, 5)),      # day-first convention
    ("05-Mar-2024", date(2024, 3, 5)),
    ("2024-03-05 00:00:00", date(2024, 3, 5)),
    ("31/02/2025", None),                  # impossible date
    ("not a date", None),
    (None, None),
])
def test_parse_date_value(raw, expected):
    assert c.parse_date_value(raw) == expected


def test_parse_dates_flags_unparseable_but_not_missing():
    parsed, bad = c.parse_dates(pd.Series(["2024-01-01", "garbage", np.nan]))
    assert parsed.iloc[0] == date(2024, 1, 1)
    assert bad.tolist() == [False, True, False]


@pytest.mark.parametrize("raw,expected", [
    ("₹1,299.00", 1299.0), ("1299", 1299.0), ("Rs. 2,500", 2500.0), ("(150)", -150.0),
    (42, 42.0), ("abc", None), (None, None),
])
def test_parse_number(raw, expected):
    assert c.parse_number(raw) == expected


@pytest.mark.parametrize("raw,expected,fixed", [
    ("0.15", 0.15, False), ("15%", 0.15, True), (15, 0.15, True), ("0", 0.0, False), (None, None, False),
])
def test_parse_discount(raw, expected, fixed):
    value, was_fixed = c.parse_discount(raw)
    assert value == pytest.approx(expected) if expected is not None else value is None
    assert was_fixed is fixed


def test_normalize_columns_and_aliases():
    df = pd.DataFrame(columns=["Transaction Date ", "QTY", "Unit-Price"])
    out = c.normalize_columns(df, {"qty": "quantity"})
    assert list(out.columns) == ["transaction_date", "quantity", "unit_price"]


def test_strip_and_nullify():
    df = pd.DataFrame({"a": ["  x ", "", "N/A", "null", "y"]})
    out = c.strip_and_nullify(df)
    assert out["a"].tolist()[0] == "x"
    assert out["a"].isna().tolist() == [False, True, True, True, False]


def test_title_text_standardises_category_spelling():
    s = pd.Series(["HOME & KITCHEN ", "home  &  kitchen", "Electronics"])
    assert c.title_text(s).tolist() == ["Home & Kitchen", "Home & Kitchen", "Electronics"]


def test_completeness_pct():
    df = pd.DataFrame({"a": [1, None], "b": [1, 2]})
    assert c.completeness_pct(df, ["a", "b"]) == 75.0
