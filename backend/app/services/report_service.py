"""Custom report generation and CSV / Excel export."""
from __future__ import annotations

import io
import time
from datetime import date

import pandas as pd
from sqlalchemy.orm import Session

from app.core.exceptions import ValidationFailedError
from app.models import ReportRun
from app.repositories import customer_repository, inventory_repository
from app.repositories.base import fetch_all, sales_filter
from app.schemas.common import FilterParams

# group-by options for the sales summary report: key -> (SQL expression, column label)
SALES_GROUPS = {
    "year": ("s.year::text", "Year"),
    "quarter": ("s.year || '-Q' || s.quarter", "Quarter"),
    "month": ("s.year_month", "Month"),
    "region": ("s.region_name", "Region"),
    "business_unit": ("s.business_unit_name", "Business unit"),
    "category": ("s.category", "Category"),
    "channel": ("s.channel_name", "Sales channel"),
    "customer_type": ("s.customer_type", "Customer type"),
    "product": ("s.product_name", "Product"),
}

REPORT_TYPES = {
    "sales_summary": "Sales summary (choose up to 3 group-by fields)",
    "product_performance": "Product performance with 90-day momentum",
    "customer_value": "Customer value with RFM segment and CLV",
    "inventory_status": "Inventory status and replenishment suggestions",
    "expense_summary": "Operational expenses by month, region and category",
}

MAX_EXPORT_ROWS = 100_000


def _sales_summary(session: Session, f: FilterParams, group_by: list[str]) -> list[dict]:
    if not group_by:
        group_by = ["month"]
    bad = [g for g in group_by if g not in SALES_GROUPS]
    if bad or len(group_by) > 3:
        raise ValidationFailedError(f"Invalid group_by {bad or group_by}. Choose up to 3 of: {', '.join(SALES_GROUPS)}")
    where, params = sales_filter(f)
    select_cols = ", ".join(f'{SALES_GROUPS[g][0]} AS "{SALES_GROUPS[g][1]}"' for g in group_by)
    group_idx = ", ".join(str(i + 1) for i in range(len(group_by)))
    return fetch_all(session, f"""
        SELECT {select_cols},
               ROUND(SUM(s.net_revenue), 2) AS "Revenue",
               ROUND(SUM(s.profit), 2) AS "Profit",
               ROUND(100.0 * SUM(s.profit) / NULLIF(SUM(s.net_revenue), 0), 2) AS "Margin %",
               SUM(s.quantity) AS "Units",
               COUNT(*) AS "Transactions",
               COUNT(DISTINCT s.customer_key) AS "Customers",
               ROUND(SUM(s.net_revenue) / NULLIF(COUNT(*), 0), 2) AS "Avg order value"
        FROM vw_sales_enriched s
        WHERE {where}
        GROUP BY {group_idx}
        ORDER BY {group_idx}
        LIMIT {MAX_EXPORT_ROWS}
    """, params)


def _product_performance(session: Session, f: FilterParams) -> list[dict]:
    from app.repositories.sales_repository import product_performance
    rows, _ = product_performance(session, f, "revenue", True, MAX_EXPORT_ROWS)
    return [{"Product code": r["product_code"], "Product": r["product_name"], "Category": r["category"],
             "Business unit": r["business_unit_name"], "Revenue": r["revenue"], "Profit": r["profit"],
             "Margin %": r["margin_pct"], "Units": r["units"], "Revenue last 90d": r["revenue_last_90d"],
             "Revenue prior 90d": r["revenue_prev_90d"], "90d change %": r["revenue_change_pct"],
             "Revenue rank": r["revenue_rank"]} for r in rows]


def _customer_value(session: Session, f: FilterParams) -> list[dict]:
    rows, _ = customer_repository.top_customers(session, f, "revenue", MAX_EXPORT_ROWS, 0)
    return [{"Customer code": r["customer_code"], "Customer": r["customer_name"], "Type": r["customer_type"],
             "Region": r["region_name"], "Revenue": r["revenue"], "Profit": r["profit"], "Orders": r["orders"],
             "Avg order value": r["avg_order_value"], "First purchase": r["first_purchase"],
             "Last purchase": r["last_purchase"], "RFM segment": r["rfm_segment"], "Cluster": r["cluster_label"],
             "Estimated CLV": r["estimated_clv"]} for r in rows]


def _inventory_status(session: Session, f: FilterParams) -> list[dict]:
    rows, _ = inventory_repository.stock_levels(session, f, None, None, "days_of_cover", False, MAX_EXPORT_ROWS, 0)
    return [{"Product code": r["product_code"], "Product": r["product_name"], "Category": r["category"],
             "Supplier": r["supplier_name"], "On hand": r["on_hand"], "Reorder point": r["reorder_point"],
             "Avg daily demand": r["avg_daily_demand"], "Days of cover": r["days_of_cover"],
             "Lead time (days)": r["lead_time_days"], "Stock value": r["stock_value"], "Status": r["stock_status"],
             "Stock-out risk": r["stockout_risk"], "Suggested order qty": r["suggested_order_qty"]} for r in rows]


def _expense_summary(session: Session, f: FilterParams) -> list[dict]:
    clauses, params = ["TRUE"], {}
    if f.start_date:
        clauses.append("d.full_date >= :start_date")
        params["start_date"] = f.start_date
    if f.end_date:
        clauses.append("d.full_date <= :end_date")
        params["end_date"] = f.end_date
    if f.regions:
        clauses.append("r.region_code = ANY(:regions)")
        params["regions"] = f.regions
    if f.business_units:
        clauses.append("b.business_unit_code = ANY(:bus)")
        params["bus"] = f.business_units
    return fetch_all(session, f"""
        SELECT d.year_month AS "Month", r.region_name AS "Region", b.business_unit_name AS "Business unit",
               e.expense_category AS "Category", ROUND(SUM(e.amount), 2) AS "Amount"
        FROM fact_expenses e
        JOIN dim_date d ON d.date_key = e.date_key
        JOIN dim_region r ON r.region_key = e.region_key
        JOIN dim_business_unit b ON b.business_unit_key = e.business_unit_key
        WHERE {' AND '.join(clauses)}
        GROUP BY 1, 2, 3, 4 ORDER BY 1, 2, 3, 4
    """, params)


def build_report(session: Session, report_type: str, f: FilterParams, group_by: list[str] | None = None) -> list[dict]:
    if report_type == "sales_summary":
        return _sales_summary(session, f, group_by or [])
    if report_type == "product_performance":
        return _product_performance(session, f)
    if report_type == "customer_value":
        return _customer_value(session, f)
    if report_type == "inventory_status":
        return _inventory_status(session, f)
    if report_type == "expense_summary":
        return _expense_summary(session, f)
    raise ValidationFailedError(f"Unknown report_type '{report_type}'. Choose one of: {', '.join(REPORT_TYPES)}")


def run_report(session: Session, report_type: str, f: FilterParams, group_by: list[str] | None,
               output_format: str, user_id: int | None) -> tuple[list[dict], float]:
    t0 = time.perf_counter()
    rows = build_report(session, report_type, f, group_by)
    duration_ms = round((time.perf_counter() - t0) * 1000, 2)
    session.add(ReportRun(report_type=report_type, output_format=output_format,
                          filters={**f.model_dump(mode="json"), "group_by": group_by or []},
                          row_count=len(rows), duration_ms=duration_ms, generated_by=user_id))
    session.commit()
    return rows, duration_ms


def to_csv_bytes(rows: list[dict]) -> bytes:
    return pd.DataFrame(rows).to_csv(index=False).encode("utf-8-sig")  # BOM so Excel shows ₹ correctly


def to_excel_bytes(rows: list[dict], report_type: str, f: FilterParams) -> bytes:
    buffer = io.BytesIO()
    df = pd.DataFrame(rows)
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Report")
        ws = writer.sheets["Report"]
        for idx, col in enumerate(df.columns, start=1):
            width = max([len(str(col))] + [len(str(v)) for v in df[col].head(200)]) + 2
            ws.column_dimensions[ws.cell(1, idx).column_letter].width = min(width, 45)
        ws.freeze_panes = "A2"
        meta = pd.DataFrame({
            "Field": ["Report", "Generated", "Filters", "Rows", "Data"],
            "Value": [REPORT_TYPES.get(report_type, report_type), date.today().isoformat(),
                      str({k: v for k, v in f.model_dump(mode="json").items() if v}), len(df),
                      "SYNTHETIC demonstration data - BizIntel"],
        })
        meta.to_excel(writer, index=False, sheet_name="About")
    return buffer.getvalue()
