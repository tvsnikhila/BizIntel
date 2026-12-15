"""Anomaly detection for sales, expenses and inventory.

Two families of methods are used, each chosen for the shape of the data:

* Robust z-score (median / MAD) - for time series. Unlike mean/std, the
  median and MAD are not distorted by the very outliers we are looking for.
      z = 0.6745 * (x - median) / MAD          flag when |z| > threshold
* Isolation Forest - for multi-feature records (transactions, stock
  adjustments) where "unusual" is a combination of several fields.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest


def robust_z(values: np.ndarray, center: float, mad: float) -> np.ndarray:
    if mad <= 0:
        mad = np.mean(np.abs(values - center)) or 1.0
    return 0.6745 * (values - center) / mad


def severity_from_score(score: float, high: float, medium: float) -> str:
    score = abs(score)
    return "High" if score >= high else ("Medium" if score >= medium else "Low")


def daily_revenue_anomalies(daily: pd.Series, threshold: float = 5.0, half_window_weeks: int = 4) -> pd.DataFrame:
    """Compare each day with the same weekday in the surrounding +/- N weeks.

    Using the same weekday removes the weekly pattern; a centred window
    removes slow seasonality. The day itself is excluded from its baseline.
    """
    daily = daily.asfreq("D", fill_value=0.0)
    rows = []
    values = daily.values
    for i, (day, value) in enumerate(daily.items()):
        neighbours = [values[i + 7 * k] for k in range(-half_window_weeks, half_window_weeks + 1)
                      if k != 0 and 0 <= i + 7 * k < len(values)]
        if len(neighbours) < 4:
            continue
        nb = np.array(neighbours)
        med = float(np.median(nb))
        mad = float(np.median(np.abs(nb - med)))
        z = float(robust_z(np.array([value]), med, mad)[0])
        if abs(z) >= threshold:
            rows.append({"date": day.date(), "observed": float(value), "expected": med, "score": z})
    return pd.DataFrame(rows, columns=["date", "observed", "expected", "score"])


def expense_anomalies(monthly: pd.DataFrame, threshold: float = 4.0) -> pd.DataFrame:
    """monthly columns: month, region, category, amount.

    1. Each region's level  = median of its own monthly amounts (per category).
    2. Seasonal index for a month = MEDIAN across regions of amount / level.
       Company-wide seasonality (e.g. festive marketing) is shared by all
       regions, and the median ignores a single region's spike.
    3. Expected = level x seasonal index; flag robust z-scores of the
       ratio observed / expected for each region & category.
    """
    df = monthly.copy()
    df["level"] = df.groupby(["region", "category"])["amount"].transform("median")
    df["ratio_to_level"] = df["amount"] / df["level"]
    df["season_index"] = df.groupby(["month", "category"])["ratio_to_level"].transform("median")
    df["expected"] = df["level"] * df["season_index"]
    df["rel"] = df["amount"] / df["expected"]
    rows = []
    for (region, category), grp in df.groupby(["region", "category"]):
        rel = grp["rel"].values
        med = float(np.median(rel))
        mad = float(np.median(np.abs(rel - med)))
        z = robust_z(rel, med, mad)
        for row, score in zip(grp.itertuples(), z):
            if abs(score) >= threshold:
                rows.append({"month": row.month, "region": region, "category": category,
                             "observed": float(row.amount), "expected": float(row.expected),
                             "ratio": float(row.rel), "score": float(score)})
    return pd.DataFrame(rows, columns=["month", "region", "category", "observed", "expected", "ratio", "score"])


def price_deviation_anomalies(tx: pd.DataFrame, threshold: float = 8.0) -> pd.DataFrame:
    """Robust z-score of log(unit price / the product's median selling price).

    Added because Isolation Forest *missed* the injected pricing errors: they
    form a small cluster (~10 % of list price) and clustered outliers "mask"
    each other in Isolation Forest. A per-product robust rule catches them.
    """
    df = tx.copy()
    df["log_ratio"] = np.log(df["unit_price"] / df.groupby("product_name")["unit_price"].transform("median"))
    med = float(df["log_ratio"].median())
    mad = float(np.median(np.abs(df["log_ratio"] - med)))
    df["score"] = robust_z(df["log_ratio"].values, med, mad)
    return df[np.abs(df["score"]) >= threshold].sort_values("score")


def transaction_anomalies(tx: pd.DataFrame, contamination: float = 0.001, random_state: int = 42) -> pd.DataFrame:
    """tx columns: transaction_id, sale_date, product_name, quantity, unit_price, list_price, discount_pct, net_revenue."""
    df = tx.copy()
    df["qty_ratio"] = df["quantity"] / df.groupby("product_name")["quantity"].transform("median").clip(lower=1)
    df["price_ratio"] = df["unit_price"] / df["list_price"]
    features = np.column_stack([np.log1p(df["qty_ratio"]), np.log(df["price_ratio"].clip(lower=1e-3)),
                                df["discount_pct"].astype(float)])
    model = IsolationForest(n_estimators=200, contamination=contamination, random_state=random_state)
    flags = model.fit_predict(features)
    df["score"] = -model.score_samples(features)  # higher = more anomalous
    return df[flags == -1].sort_values("score", ascending=False)


def inventory_adjustment_anomalies(adj: pd.DataFrame, contamination: float = 0.005,
                                   random_state: int = 42) -> pd.DataFrame:
    """adj columns: movement_id, movement_date, product_name, quantity (negative), unit_cost, avg_weekly_shipped."""
    df = adj.copy()
    df["units_lost"] = df["quantity"].abs()
    df["value_lost"] = df["units_lost"] * df["unit_cost"]
    df["weeks_of_sales_lost"] = df["units_lost"] / df["avg_weekly_shipped"].clip(lower=0.5)
    features = np.column_stack([np.log1p(df["units_lost"]), np.log1p(df["value_lost"]),
                                np.log1p(df["weeks_of_sales_lost"])])
    model = IsolationForest(n_estimators=200, contamination=contamination, random_state=random_state)
    flags = model.fit_predict(features)
    df["score"] = -model.score_samples(features)
    return df[flags == -1].sort_values("score", ascending=False)
