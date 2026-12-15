"""Machine-learning evaluation tests: metrics, leakage-free splits, models, segmentation, anomalies."""
import numpy as np
import pandas as pd
import pytest

from app.ml import anomalies as anom
from app.ml import forecasting as fc
from app.ml import segmentation as seg


def test_metrics_known_values():
    actual, pred = [100, 200, 300], [110, 190, 330]
    assert fc.mae(actual, pred) == pytest.approx(50 / 3)
    assert fc.rmse(actual, pred) == pytest.approx(np.sqrt((100 + 100 + 900) / 3))
    assert fc.mape(actual, pred) == pytest.approx((0.1 + 0.05 + 0.1) / 3 * 100)


def test_mape_is_none_when_actuals_contain_zero():
    assert fc.mape([0, 10], [1, 10]) is None


def test_chronological_split_has_no_leakage():
    s = pd.Series(range(100), index=pd.date_range("2024-01-01", periods=100, freq="7D"))
    train, test = fc.chronological_split(s, 16)
    assert len(test) == 16 and len(train) == 84
    assert train.index.max() < test.index.min()  # every test week is after every train week


def _seasonal_series(weeks=120, seed=0):
    rng = np.random.default_rng(seed)
    t = np.arange(weeks)
    values = 1000 * (1.002 ** t) * (1 + 0.3 * np.sin(2 * np.pi * t / 52.18)) + rng.normal(0, 20, weeks)
    return pd.Series(values, index=pd.date_range("2023-01-02", periods=weeks, freq="7D"))


def test_seasonal_naive_repeats_last_season():
    s = _seasonal_series()
    model = fc.SeasonalNaive().fit(s.iloc[:100])
    pred = model.predict(5)
    np.testing.assert_allclose(pred, s.iloc[48:53].values)


def test_models_only_see_training_data():
    """Changing the test window must not change the predictions (no look-ahead)."""
    s = _seasonal_series()
    s2 = s.copy()
    s2.iloc[-16:] = s2.iloc[-16:] * 10  # corrupt the future
    out1 = fc.evaluate_and_forecast(s, test_weeks=16, horizon=4)
    out2 = fc.evaluate_and_forecast(s2, test_weeks=16, horizon=4)
    for a, b in zip(out1.scores, out2.scores):
        np.testing.assert_allclose(a.test_predictions, b.test_predictions)


def test_ridge_beats_naive_on_clean_seasonal_trend():
    out = fc.evaluate_and_forecast(_seasonal_series(), test_weeks=16, horizon=8)
    scores = {s.model_name: s.mae for s in out.scores}
    assert scores["ridge_fourier"] < scores["seasonal_naive"]
    assert out.selected == min(scores, key=scores.get)
    assert len(out.future) == 8 and np.all(out.lower <= out.future) and np.all(out.future <= out.upper)


def test_forecast_requires_enough_history():
    with pytest.raises(ValueError):
        fc.evaluate_and_forecast(_seasonal_series(weeks=40))


def test_weekly_series_drops_partial_weeks():
    days = pd.DataFrame({"d": pd.date_range("2024-01-03", "2024-01-31"), "v": 1.0})  # starts on a Wednesday
    weekly = fc.weekly_series(days, "d", "v")
    assert (weekly == 7).all()
    assert weekly.index[0] == pd.Timestamp("2024-01-08")


def test_rfm_scores_and_segments():
    ref = pd.Timestamp("2025-01-01")
    tx = pd.DataFrame({
        "customer_key": [1] * 20 + [2] * 1 + [3, 3, 4, 5, 6, 7, 8, 9, 10],
        "sale_date": [ref - pd.Timedelta(days=i) for i in range(1, 21)] + [ref - pd.Timedelta(days=700)]
                     + [ref - pd.Timedelta(days=d) for d in [5, 300, 50, 80, 120, 200, 250, 400, 500]],
        "net_revenue": [1000.0] * 20 + [50.0] + [200.0] * 9,
        "profit": [200.0] * 20 + [10.0] + [40.0] * 9,
    })
    rfm = seg.rfm_table(tx, ref)
    assert set(rfm[["r_score", "f_score", "m_score"]].stack().unique()) <= {1, 2, 3, 4, 5}
    assert rfm.loc[1, "rfm_segment"] == "Champions"
    assert rfm.loc[2, "rfm_segment"] in {"Lost", "Hibernating"}
    assert rfm.loc[1, "frequency"] == 20 and rfm.loc[1, "monetary"] == 20000


def test_clv_uses_churn_lifespan():
    ref = pd.Timestamp("2025-01-01")
    rfm = pd.DataFrame({"frequency": [10], "monetary": [10000.0], "profit": [2000.0],
                        "first_purchase": [ref - pd.Timedelta(days=365)]})
    clv = seg.estimate_clv(rfm, ref, churn_rate=0.5)
    # AOV 1000 x ~10 orders/yr x 20% margin x 2 years = ~4000
    assert clv.iloc[0] == pytest.approx(4000, rel=0.01)


def test_daily_anomaly_detects_injected_spike():
    idx = pd.date_range("2025-01-01", periods=120, freq="D")
    rng = np.random.default_rng(1)
    s = pd.Series(1000 + rng.normal(0, 30, 120), index=idx)
    s.iloc[60] = 5000
    found = anom.daily_revenue_anomalies(s)
    assert pd.Timestamp(idx[60]).date() in set(found["date"])
    assert len(found) <= 3


def test_expense_anomaly_ignores_company_wide_seasonality():
    rows = []
    for m in pd.date_range("2024-01-01", periods=24, freq="MS"):
        for region in ["A", "B", "C", "D", "E"]:
            amount = 100.0 * (1.8 if m.month in (9, 10) else 1.0)  # seasonal peak for everyone
            if region == "C" and m == pd.Timestamp("2025-05-01"):
                amount *= 3  # one genuine regional spike
            rows.append({"month": m, "region": region, "category": "Marketing", "amount": amount})
    found = anom.expense_anomalies(pd.DataFrame(rows))
    assert list(zip(found["region"], found["month"])) == [("C", pd.Timestamp("2025-05-01"))]


def test_price_deviation_catches_clustered_pricing_errors():
    rng = np.random.default_rng(3)
    n = 2000
    tx = pd.DataFrame({"product_name": rng.choice(["A", "B", "C"], n), "unit_price": 0.0})
    base = tx["product_name"].map({"A": 100.0, "B": 2500.0, "C": 40.0})
    tx["unit_price"] = base * (1 + rng.normal(0, 0.015, n))
    tx.loc[:9, "unit_price"] = base[:10] * 0.1  # ten clustered errors
    found = anom.price_deviation_anomalies(tx)
    assert set(range(10)) <= set(found.index)
    assert len(found) <= 12
