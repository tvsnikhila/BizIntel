"""Business KPI correctness: API numbers must equal an independent recomputation."""
import pandas as pd
import pytest
from sqlalchemy import text

API = "/api/v1"


def _facts(db, start, end):
    return pd.read_sql(text("""
        SELECT f.net_revenue::float AS revenue, f.profit::float AS profit, f.customer_key, f.quantity, r.region_code
        FROM fact_sales f JOIN dim_date d ON d.date_key = f.date_key JOIN dim_region r ON r.region_key = f.region_key
        WHERE d.full_date BETWEEN :s AND :e"""), db.connection(), params={"s": start, "e": end})


def test_kpis_match_independent_calculation(client, auth, db):
    cur = _facts(db, "2025-01-01", "2025-12-31")
    prev = _facts(db, "2024-01-01", "2024-12-31")
    k = client.get(f"{API}/executive/kpis", params={"start_date": "2025-01-01", "end_date": "2025-12-31"}, headers=auth["manager"]).json()
    assert k["total_revenue"] == pytest.approx(cur.revenue.sum(), abs=1)
    assert k["total_profit"] == pytest.approx(cur.profit.sum(), abs=1)
    assert k["profit_margin_pct"] == pytest.approx(round(cur.profit.sum() / cur.revenue.sum() * 100, 2), abs=0.01)
    assert k["total_transactions"] == len(cur)
    assert k["total_customers"] == cur.customer_key.nunique()
    assert k["units_sold"] == cur.quantity.sum()
    growth = (cur.revenue.sum() - prev.revenue.sum()) / prev.revenue.sum() * 100
    assert k["sales_growth_pct"] == pytest.approx(round(growth, 2), abs=0.01)
    assert k["comparison_start"] == "2024-01-01"


def test_region_totals_reconcile_to_company_total(client, auth):
    params = {"start_date": "2025-01-01", "end_date": "2025-12-31"}
    regions = client.get(f"{API}/executive/regions", params=params, headers=auth["manager"]).json()
    k = client.get(f"{API}/executive/kpis", params=params, headers=auth["manager"]).json()
    assert sum(r["revenue"] for r in regions) == pytest.approx(k["total_revenue"], abs=1)


def test_repeat_purchase_rate(client, auth, db):
    cur = _facts(db, "2025-01-01", "2025-12-31")
    orders = cur.groupby("customer_key").size()
    s = client.get(f"{API}/customers/summary", params={"start_date": "2025-01-01", "end_date": "2025-12-31"}, headers=auth["analyst"]).json()
    assert s["repeat_purchase_rate_pct"] == pytest.approx(round((orders >= 2).mean() * 100, 2), abs=0.01)


def test_monthly_growth_matches_manual(client, auth, db):
    rows = client.get(f"{API}/sales/growth/monthly", headers=auth["analyst"]).json()
    by_month = {r["month"]: r["revenue"] for r in rows}
    mar = next(r for r in rows if r["month"] == "2025-03-01")
    assert mar["mom_growth_pct"] == pytest.approx(round((by_month["2025-03-01"] - by_month["2025-02-01"]) / by_month["2025-02-01"] * 100, 2), abs=0.01)
    assert mar["yoy_growth_pct"] == pytest.approx(round((by_month["2025-03-01"] - by_month["2024-03-01"]) / by_month["2024-03-01"] * 100, 2), abs=0.01)


def test_inventory_stock_equals_sum_of_movements(db, client, auth):
    expected = db.execute(text("SELECT SUM(quantity) FROM fact_inventory")).scalar()
    s = client.get(f"{API}/inventory/summary", headers=auth["analyst"]).json()
    assert s["units_on_hand"] == pytest.approx(float(expected))


def test_inventory_turnover_formula(client, auth, db):
    t = client.get(f"{API}/inventory/turnover", params={"start_date": "2025-01-01", "end_date": "2025-12-31"}, headers=auth["analyst"]).json()
    for row in t:
        expected = row["cogs"] / row["avg_inventory_value"] * 12 / row["months"]
        assert row["annual_turnover"] == pytest.approx(expected, abs=0.01)


def test_analytics_detected_injected_stories(seeded, db, client, auth):
    """The synthetic data contains known stories; the analytics should find them."""
    recs = client.get(f"{API}/recommendations", headers=auth["admin"]).json()
    codes = {r["rule_code"] for r in recs}
    assert "REGION_DECLINE" in codes
    assert any("East" in r["title"] for r in recs if r["rule_code"] == "REGION_DECLINE")
    assert "SUPPLIER_RELIABILITY" in codes
    for r in recs:  # every recommendation is explainable
        assert r["evidence"] and r["suggested_action"] and r["priority"] in {"High", "Medium", "Low"}
    # (the 2025-07-15 flash-sale spike is too noisy to assert on this small test sample;
    #  docs/ML_EVALUATION.md reports detection on the full dataset)
    west = db.execute(text("SELECT COUNT(*) FROM anomaly WHERE entity='West / Marketing' AND anomaly_date='2025-08-01'")).scalar()
    assert west == 1


def test_forecast_evaluation_stored_and_sane(db):
    rows = db.execute(text("SELECT * FROM model_evaluation WHERE scope_type='total'")).mappings().all()
    assert len(rows) == 3 and sum(r["is_selected"] for r in rows) == 1
    for r in rows:
        assert r["test_start"] > r["train_end"]  # chronological split
        assert r["mae"] > 0 and r["rmse"] >= r["mae"]
