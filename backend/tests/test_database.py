"""Database tests: constraints, keys, views and migrations."""
import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from app.database import engine

VIEWS = ["vw_sales_enriched", "vw_monthly_sales_kpis", "vw_region_monthly_performance", "vw_product_performance",
         "vw_customer_value", "vw_inventory_monthly_balance", "vw_inventory_status", "vw_supplier_performance",
         "vw_expense_monthly", "vw_customer_retention_monthly"]


def test_star_schema_tables_exist(seeded):
    tables = set(inspect(engine).get_table_names())
    for t in ["fact_sales", "fact_inventory", "fact_expenses", "dim_customer", "dim_product", "dim_region",
              "dim_business_unit", "dim_date", "dim_sales_channel", "dim_supplier"]:
        assert t in tables


def test_foreign_keys_defined(seeded):
    fks = {fk["referred_table"] for fk in inspect(engine).get_foreign_keys("fact_sales")}
    assert {"dim_date", "dim_customer", "dim_product", "dim_region", "dim_business_unit", "dim_sales_channel"} <= fks


@pytest.mark.parametrize("view", VIEWS)
def test_reporting_views_query(db, view):
    db.execute(text(f"SELECT * FROM {view} LIMIT 5")).fetchall()


def test_migration_is_at_head(db):
    assert db.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0002"


def _sample_fact(db):
    return db.execute(text("SELECT date_key, customer_key, product_key, region_key, business_unit_key, channel_key "
                           "FROM fact_sales LIMIT 1")).mappings().one()


def test_unique_transaction_id(db):
    existing = db.execute(text("SELECT transaction_id FROM fact_sales LIMIT 1")).scalar()
    k = _sample_fact(db)
    with pytest.raises(IntegrityError):
        db.execute(text("""INSERT INTO fact_sales (transaction_id, date_key, customer_key, product_key, region_key,
            business_unit_key, channel_key, quantity, unit_price, discount_pct, gross_amount, net_revenue, cost_amount, profit)
            VALUES (:t, :date_key, :customer_key, :product_key, :region_key, :business_unit_key, :channel_key,
                    1, 10, 0, 10, 10, 5, 5)"""), {"t": existing, **k})
    db.rollback()


def test_check_constraint_rejects_negative_quantity(db):
    k = _sample_fact(db)
    with pytest.raises(IntegrityError):
        db.execute(text("""INSERT INTO fact_sales (transaction_id, date_key, customer_key, product_key, region_key,
            business_unit_key, channel_key, quantity, unit_price, discount_pct, gross_amount, net_revenue, cost_amount, profit)
            VALUES ('TEST-NEG', :date_key, :customer_key, :product_key, :region_key, :business_unit_key, :channel_key,
                    -1, 10, 0, 10, 10, 5, 5)"""), dict(k))
    db.rollback()


def test_foreign_key_rejects_unknown_product(db):
    k = dict(_sample_fact(db))
    k["product_key"] = 999999
    with pytest.raises(IntegrityError):
        db.execute(text("""INSERT INTO fact_sales (transaction_id, date_key, customer_key, product_key, region_key,
            business_unit_key, channel_key, quantity, unit_price, discount_pct, gross_amount, net_revenue, cost_amount, profit)
            VALUES ('TEST-FK', :date_key, :customer_key, :product_key, :region_key, :business_unit_key, :channel_key,
                    1, 10, 0, 10, 10, 5, 5)"""), k)
    db.rollback()


def test_monthly_kpi_view_window_functions(db):
    rows = db.execute(text("SELECT * FROM vw_monthly_sales_kpis ORDER BY year_month")).mappings().all()
    assert rows[0]["revenue_prev_month"] is None
    second = rows[1]
    expected = round(100 * (float(second["revenue"]) - float(rows[0]["revenue"])) / float(rows[0]["revenue"]), 2)
    assert float(second["mom_growth_pct"]) == pytest.approx(expected, abs=0.01)
    assert rows[12]["revenue_same_month_last_year"] == rows[0]["revenue"]
