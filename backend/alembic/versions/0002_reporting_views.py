"""Create the reporting views used by the API and Power BI.

Revision ID: 0002
Revises: 0001
"""
from pathlib import Path

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

VIEWS_SQL = Path(__file__).resolve().parents[2] / "app" / "sql" / "reporting_views.sql"

VIEW_NAMES = [
    "vw_customer_retention_monthly",
    "vw_expense_monthly",
    "vw_supplier_performance",
    "vw_inventory_status",
    "vw_inventory_monthly_balance",
    "vw_customer_value",
    "vw_product_performance",
    "vw_region_monthly_performance",
    "vw_monthly_sales_kpis",
    "vw_sales_enriched",
]


def upgrade() -> None:
    op.execute(VIEWS_SQL.read_text(encoding="utf-8"))


def downgrade() -> None:
    for name in VIEW_NAMES:
        op.execute(f"DROP VIEW IF EXISTS {name}")
