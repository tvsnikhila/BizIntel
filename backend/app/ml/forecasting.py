"""Weekly sales / demand forecasting with honest, leakage-free evaluation.

Models compared (all explainable):

1. seasonal_naive         y(t) = y(t - 52 weeks)                      <- required baseline
2. seasonal_naive_growth  y(t) = y(t - 52) x recent year-over-year growth factor
3. ridge_fourier          Ridge regression on log(sales) with a linear trend and
                          Fourier terms for yearly seasonality (alpha chosen by
                          time-series cross-validation on the TRAINING data only)

Evaluation: chronological split - the last `test_weeks` weeks are held out;
models only ever see data before the test window. Metrics: MAE, RMSE and
MAPE (MAPE is skipped if any actual value is near zero, where it explodes).
The model with the lowest test MAE is refitted on all data to forecast ahead.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.model_selection import TimeSeriesSplit

SEASON = 52
WEEKS_PER_YEAR = 365.25 / 7


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------

def mae(actual, predicted) -> float:
    a, p = np.asarray(actual, float), np.asarray(predicted, float)
    return float(np.mean(np.abs(a - p)))


def rmse(actual, predicted) -> float:
    a, p = np.asarray(actual, float), np.asarray(predicted, float)
    return float(np.sqrt(np.mean((a - p) ** 2)))


def mape(actual, predicted, min_abs_actual: float = 1e-6) -> float | None:
    """Mean absolute percentage error in %. Returns None when undefined/unstable."""
    a, p = np.asarray(actual, float), np.asarray(predicted, float)
    if len(a) == 0 or np.any(np.abs(a) <= min_abs_actual):
        return None
    return float(np.mean(np.abs((a - p) / a)) * 100)


def chronological_split(series: pd.Series, test_size: int) -> tuple[pd.Series, pd.Series]:
    if test_size <= 0 or test_size >= len(series):
        raise ValueError("test_size must be between 1 and len(series) - 1")
    return series.iloc[:-test_size], series.iloc[-test_size:]


# ---------------------------------------------------------------------------
# Models (fit on history -> predict a horizon of future weeks)
# ---------------------------------------------------------------------------

class SeasonalNaive:
    name = "seasonal_naive"

    def fit(self, history: pd.Series):
        if len(history) < SEASON:
            raise ValueError("Seasonal naive needs at least one full season (52 weeks) of history")
        self.history = history.astype(float)
        return self

    def predict(self, horizon: int) -> np.ndarray:
        h = self.history.values
        # week T+k uses the value from 52 weeks earlier (repeat last season if horizon > 52)
        return np.array([h[len(h) - SEASON + (k % SEASON)] for k in range(horizon)])


class SeasonalNaiveGrowth(SeasonalNaive):
    name = "seasonal_naive_growth"

    def fit(self, history: pd.Series, window: int = 26):
        super().fit(history)
        h = self.history.values
        if len(h) >= SEASON + window:
            recent = h[-window:].sum()
            year_ago = h[-window - SEASON:-SEASON].sum()
            self.growth = float(recent / year_ago) if year_ago > 0 else 1.0
        else:
            self.growth = 1.0
        self.growth = float(np.clip(self.growth, 0.5, 2.0))  # guard against extreme extrapolation
        return self

    def predict(self, horizon: int) -> np.ndarray:
        return super().predict(horizon) * self.growth


class RidgeFourier:
    name = "ridge_fourier"

    def __init__(self, n_harmonics: int = 4, alphas=(0.1, 1.0, 3.0, 10.0, 30.0, 100.0, 300.0)):
        self.n_harmonics, self.alphas = n_harmonics, alphas

    def _features(self, t: np.ndarray) -> np.ndarray:
        cols = [t / WEEKS_PER_YEAR]
        for k in range(1, self.n_harmonics + 1):
            cols.append(np.sin(2 * np.pi * k * t / WEEKS_PER_YEAR))
            cols.append(np.cos(2 * np.pi * k * t / WEEKS_PER_YEAR))
        return np.column_stack(cols)

    def fit(self, history: pd.Series):
        y = np.log1p(np.clip(history.values.astype(float), 0, None))
        t = np.arange(len(y), dtype=float)
        X = self._features(t)
        # choose alpha with expanding-window CV inside the training data only
        best_alpha, best_err = self.alphas[0], np.inf
        splitter = TimeSeriesSplit(n_splits=4, test_size=max(4, len(y) // 10))
        for alpha in self.alphas:
            errs = []
            for tr, va in splitter.split(X):
                model = Ridge(alpha=alpha).fit(X[tr], y[tr])
                errs.append(mae(np.expm1(y[va]), np.expm1(model.predict(X[va]))))
            if np.mean(errs) < best_err:
                best_alpha, best_err = alpha, float(np.mean(errs))
        self.alpha = best_alpha
        self.model = Ridge(alpha=best_alpha).fit(X, y)
        self.n = len(y)
        self.fitted = np.expm1(self.model.predict(X))
        return self

    def predict(self, horizon: int) -> np.ndarray:
        t = np.arange(self.n, self.n + horizon, dtype=float)
        return np.clip(np.expm1(self.model.predict(self._features(t))), 0, None)


MODEL_FACTORIES = [SeasonalNaive, SeasonalNaiveGrowth, RidgeFourier]


# ---------------------------------------------------------------------------
# Evaluation + forecast for one series
# ---------------------------------------------------------------------------

@dataclass
class ModelScore:
    model_name: str
    mae: float
    rmse: float
    mape: float | None
    test_predictions: np.ndarray
    notes: str = ""


@dataclass
class ForecastOutput:
    series: pd.Series  # weekly actuals (index = week start)
    train_end: pd.Timestamp
    test_start: pd.Timestamp
    scores: list[ModelScore]
    selected: str
    future_index: pd.DatetimeIndex
    future: np.ndarray
    lower: np.ndarray
    upper: np.ndarray
    fitted: np.ndarray | None = None  # in-sample fit of selected model on full data (if available)
    extra: dict = field(default_factory=dict)


def weekly_series(df: pd.DataFrame, date_col: str, value_col: str) -> pd.Series:
    """Aggregate daily rows into complete weeks (Monday start); drop a partial last week."""
    s = df.groupby(pd.to_datetime(df[date_col]))[value_col].sum()
    if s.empty:
        return s
    full_index = pd.date_range(s.index.min(), s.index.max(), freq="D")
    s = s.reindex(full_index, fill_value=0)
    weekly = s.resample("W-MON", label="left", closed="left").agg(["sum", "count"])
    weekly = weekly[weekly["count"] == 7]["sum"]
    return weekly.astype(float)


def evaluate_and_forecast(series: pd.Series, test_weeks: int = 16, horizon: int = 26) -> ForecastOutput:
    if len(series) < SEASON + test_weeks + 4:
        raise ValueError(f"Need at least {SEASON + test_weeks + 4} weeks of data, got {len(series)}")
    train, test = chronological_split(series, test_weeks)
    scores = []
    for factory in MODEL_FACTORIES:
        model = factory().fit(train)
        pred = model.predict(len(test))
        note = f"alpha={model.alpha}" if hasattr(model, "alpha") else (
            f"growth_factor={model.growth:.3f}" if hasattr(model, "growth") else "")
        scores.append(ModelScore(factory.name, mae(test, pred), rmse(test, pred), mape(test, pred), pred, note))
    best = min(scores, key=lambda s: s.mae)
    final = next(f for f in MODEL_FACTORIES if f.name == best.model_name)().fit(series)
    future = final.predict(horizon)
    # Prediction interval from the held-out error (honest, not in-sample): +/- 1.96 * test RMSE
    band = 1.96 * best.rmse
    future_index = pd.date_range(series.index[-1] + pd.Timedelta(weeks=1), periods=horizon, freq="7D")
    return ForecastOutput(
        series=series, train_end=train.index[-1], test_start=test.index[0], scores=scores,
        selected=best.model_name, future_index=future_index, future=future,
        lower=np.clip(future - band, 0, None), upper=future + band,
        fitted=getattr(final, "fitted", None),
    )
