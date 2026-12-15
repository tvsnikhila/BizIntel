"""Reusable, framework-free cleaning helpers (pure functions -> easy to unit test)."""
from __future__ import annotations

import re
from datetime import date, datetime

import numpy as np
import pandas as pd

# Accepted date formats, tried in order. Slash dates are interpreted as
# DAY/MONTH/YEAR (Indian & UK convention) - documented in docs/ETL.md.
DATE_FORMATS = ["%Y-%m-%d", "%d/%m/%Y", "%d-%b-%Y", "%d-%m-%Y", "%Y/%m/%d", "%d %b %Y", "%b %d, %Y"]

_NULL_TOKENS = {"", "nan", "none", "null", "n/a", "na", "-", "?"}


def normalize_column_name(name: str) -> str:
    """'Transaction Date ' -> 'transaction_date'."""
    name = str(name).strip().lower()
    name = re.sub(r"[^0-9a-z]+", "_", name)
    return name.strip("_")


def normalize_columns(df: pd.DataFrame, aliases: dict[str, str] | None = None) -> pd.DataFrame:
    df = df.rename(columns={c: normalize_column_name(c) for c in df.columns})
    if aliases:
        df = df.rename(columns={k: v for k, v in aliases.items() if k in df.columns and v not in df.columns})
    return df


def strip_and_nullify(df: pd.DataFrame) -> pd.DataFrame:
    """Trim whitespace in every text cell and turn null-like tokens into NaN."""
    out = df.copy()
    for col in out.columns:
        s = out[col]
        if s.dtype == object or pd.api.types.is_string_dtype(s):
            s = s.astype("string").str.strip()
            s = s.mask(s.str.lower().isin(_NULL_TOKENS))
            out[col] = s.astype(object).where(s.notna(), np.nan)
    return out


def parse_date_value(value) -> date | None:
    if value is None or (isinstance(value, float) and np.isnan(value)) or value is pd.NA:
        return None
    if isinstance(value, (datetime, pd.Timestamp)):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    # Excel sometimes yields '2024-03-05 00:00:00'
    if len(text) >= 19 and text[10] == " " and text[11:19] == "00:00:00":
        text = text[:10]
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def parse_dates(series: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Return (parsed dates, mask of values that were present but unparseable)."""
    parsed = series.map(parse_date_value)
    unparseable = series.notna() & parsed.isna()
    return parsed, unparseable


def is_iso_date(series: pd.Series) -> pd.Series:
    return series.astype("string").str.fullmatch(r"\d{4}-\d{2}-\d{2}").fillna(False).astype(bool)


_MONEY_RE = re.compile(r"[₹$€£,\s]|INR|Rs\.?", re.IGNORECASE)


def parse_number(value) -> float | None:
    """Parse numbers that may contain currency symbols/thousand separators."""
    if value is None or value is pd.NA:
        return None
    if isinstance(value, (int, float, np.integer, np.floating)):
        return None if (isinstance(value, float) and np.isnan(value)) else float(value)
    text = _MONEY_RE.sub("", str(value))
    if text.startswith("(") and text.endswith(")"):  # accounting negative
        text = "-" + text[1:-1]
    try:
        return float(text)
    except ValueError:
        return None


def parse_numbers(series: pd.Series) -> tuple[pd.Series, pd.Series]:
    parsed = series.map(parse_number).astype(float)
    unparseable = series.notna() & parsed.isna()
    return parsed, unparseable


def is_plain_number(series: pd.Series) -> pd.Series:
    return series.astype("string").str.fullmatch(r"-?\d+(\.\d+)?").fillna(False).astype(bool)


def parse_discount(value) -> tuple[float | None, bool]:
    """Return (fraction, was_fixed). Accepts 0.15, '15%', 15 (meaning 15 %)."""
    if value is None or value is pd.NA or (isinstance(value, float) and np.isnan(value)):
        return None, False
    text = str(value).strip()
    fixed = False
    if text.endswith("%"):
        text, fixed = text[:-1], True
        number = parse_number(text)
        return (None if number is None else number / 100.0), fixed
    number = parse_number(text)
    if number is None:
        return None, False
    if 1 < number <= 100:  # clearly a percentage written as a whole number
        return number / 100.0, True
    return number, fixed


def title_text(series: pd.Series) -> pd.Series:
    """'HOME & KITCHEN ' -> 'Home & Kitchen' (collapses inner whitespace too)."""
    s = series.astype("string").str.strip().str.replace(r"\s+", " ", regex=True)
    return s.str.title().astype(object).where(s.notna(), np.nan)


def map_with_aliases(series: pd.Series, aliases: dict[str, str]) -> pd.Series:
    """Map free-text values to canonical codes using a lowercase alias table."""
    key = series.astype("string").str.strip().str.lower()
    return key.map(aliases).astype(object)


def completeness_pct(df: pd.DataFrame, columns: list[str]) -> float:
    cols = [c for c in columns if c in df.columns]
    if df.empty or not cols:
        return 100.0
    return round(100.0 * float(df[cols].notna().to_numpy().mean()), 2)
