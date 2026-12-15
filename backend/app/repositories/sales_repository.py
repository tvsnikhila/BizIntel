"""SQL for sales & KPI analytics (reads the vw_sales_enriched reporting view)."""
from datetime import date

from sqlalchemy.orm import Session

from app.repositories.base import fetch_all, fetch_one, sales_filter
from app.schemas.common import FilterParams

# Whitelisted grouping dimensions -> (SQL column for the label, SQL column for the code)
DIMENSIONS = {
    "region": ("s.region_name", "s.region_code"),
    "business_unit": ("s.business_unit_name", "s.business_unit_code"),
    "category": ("s.category", "s.category"),
    "subcategory": ("s.category || ' / ' || s.subcategory", "s.subcategory"),
    "channel": ("s.channel_name", "s.channel_code"),
    "customer_type": ("s.customer_type", "s.customer_type"),
    "product": ("s.product_name", "s.product_code"),
}
GRANULARITY = {"day": "day", "week": "week", "month": "month", "quarter": "quarter", "year": "year"}


def totals(session: Session, f: FilterParams) -> dict:
    where, params = sales_filter(f)
    return fetch_one(session, f"""
        SELECT COALESCE(SUM(s.net_revenue), 0)   AS revenue,
               COALESCE(SUM(s.profit), 0)        AS profit,
               COALESCE(SUM(s.cost_amount), 0)   AS cost,
               COALESCE(SUM(s.gross_amount), 0)  AS gross_sales,
               COALESCE(SUM(s.quantity), 0)      AS units,
               COUNT(*)                          AS transactions,
               COUNT(DISTINCT s.customer_key)    AS customers
        FROM vw_sales_enriched s
        WHERE {where}
    """, params)


def trend(session: Session, f: FilterParams, granularity: str = "month") -> list[dict]:
    unit = GRANULARITY[granularity]
    where, params = sales_filter(f)
    return fetch_all(session, f"""
        SELECT DATE_TRUNC('{unit}', s.sale_date)::date AS period,
               SUM(s.net_revenue) AS revenue,
               SUM(s.profit)      AS profit,
               SUM(s.quantity)    AS units,
               COUNT(*)           AS transactions,
               ROUND(100.0 * SUM(s.profit) / NULLIF(SUM(s.net_revenue), 0), 2) AS margin_pct
        FROM vw_sales_enriched s
        WHERE {where}
        GROUP BY 1
        ORDER BY 1
    """, params)


def breakdown(session: Session, f: FilterParams, dimension: str, limit: int | None = None) -> list[dict]:
    label, code = DIMENSIONS[dimension]
    where, params = sales_filter(f)
    limit_sql = ""
    if limit:
        limit_sql = "LIMIT :limit"
        params["limit"] = limit
    return fetch_all(session, f"""
        WITH grouped AS (
            SELECT {label} AS name, {code} AS code,
                   SUM(s.net_revenue) AS revenue, SUM(s.profit) AS profit,
                   SUM(s.quantity) AS units, COUNT(*) AS transactions,
                   COUNT(DISTINCT s.customer_key) AS customers
            FROM vw_sales_enriched s
            WHERE {where}
            GROUP BY 1, 2
        )
        SELECT name, code, revenue, profit, units, transactions, customers,
               ROUND(100.0 * profit / NULLIF(revenue, 0), 2)              AS margin_pct,
               ROUND(100.0 * revenue / NULLIF(SUM(revenue) OVER (), 0), 2) AS share_pct
        FROM grouped
        ORDER BY revenue DESC
        {limit_sql}
    """, params)


def monthly_growth(session: Session, f: FilterParams) -> list[dict]:
    """Monthly revenue with MoM and YoY growth computed with LAG() window functions.

    Date filters are applied AFTER the window calculation so that the first
    month in the selected range still has a previous month / previous year to
    compare against.
    """
    where, params = sales_filter(f, include_dates=False)
    date_where = []
    if f.start_date:
        date_where.append("month >= DATE_TRUNC('month', CAST(:start_date AS date))")
        params["start_date"] = f.start_date
    if f.end_date:
        date_where.append("month <= :end_date")
        params["end_date"] = f.end_date
    outer = ("WHERE " + " AND ".join(date_where)) if date_where else ""
    return fetch_all(session, f"""
        WITH monthly AS (
            SELECT DATE_TRUNC('month', s.sale_date)::date AS month,
                   SUM(s.net_revenue) AS revenue, SUM(s.profit) AS profit
            FROM vw_sales_enriched s
            WHERE {where}
            GROUP BY 1
        ),
        with_lags AS (
            SELECT month, revenue, profit,
                   LAG(revenue) OVER (ORDER BY month)                         AS prev_month_revenue,
                   (SELECT m2.revenue FROM monthly m2
                     WHERE m2.month = (m.month - INTERVAL '1 year')::date)    AS prev_year_revenue
            FROM monthly m
        )
        SELECT month, revenue, profit, prev_month_revenue, prev_year_revenue,
               ROUND(100.0 * (revenue - prev_month_revenue) / NULLIF(prev_month_revenue, 0), 2) AS mom_growth_pct,
               ROUND(100.0 * (revenue - prev_year_revenue) / NULLIF(prev_year_revenue, 0), 2)   AS yoy_growth_pct
        FROM with_lags
        {outer}
        ORDER BY month
    """, params)


def yearly(session: Session, f: FilterParams) -> list[dict]:
    where, params = sales_filter(f)
    return fetch_all(session, f"""
        SELECT s.year, SUM(s.net_revenue) AS revenue, SUM(s.profit) AS profit, COUNT(*) AS transactions,
               ROUND(100.0 * (SUM(s.net_revenue) - LAG(SUM(s.net_revenue)) OVER (ORDER BY s.year))
                     / NULLIF(LAG(SUM(s.net_revenue)) OVER (ORDER BY s.year), 0), 2) AS yoy_growth_pct
        FROM vw_sales_enriched s
        WHERE {where}
        GROUP BY s.year
        ORDER BY s.year
    """, params)


PRODUCT_SORTS = {"revenue": "revenue", "profit": "profit", "margin": "margin_pct", "units": "units",
                 "change": "revenue_change_pct"}


def product_performance(session: Session, f: FilterParams, sort: str, descending: bool,
                        limit: int, offset: int = 0, min_prev_revenue: float = 0.0) -> tuple[list[dict], int]:
    """Per-product totals plus recent momentum (last 90 days vs the 90 days before)."""
    where, params = sales_filter(f)
    params.update({"limit": limit, "offset": offset, "min_prev": min_prev_revenue})
    order = f"{PRODUCT_SORTS[sort]} {'DESC' if descending else 'ASC'} NULLS LAST"
    rows = fetch_all(session, f"""
        WITH filtered AS (
            SELECT s.* FROM vw_sales_enriched s WHERE {where}
        ),
        ref AS (SELECT MAX(sale_date) AS ref_date FROM filtered),
        per_product AS (
            SELECT f.product_code, f.product_name, f.category, f.business_unit_name,
                   SUM(f.net_revenue) AS revenue, SUM(f.profit) AS profit, SUM(f.quantity) AS units,
                   COUNT(*) AS transactions,
                   SUM(CASE WHEN f.sale_date > ref.ref_date - 90 THEN f.net_revenue ELSE 0 END) AS revenue_last_90d,
                   SUM(CASE WHEN f.sale_date <= ref.ref_date - 90 AND f.sale_date > ref.ref_date - 180
                            THEN f.net_revenue ELSE 0 END) AS revenue_prev_90d
            FROM filtered f CROSS JOIN ref
            GROUP BY f.product_code, f.product_name, f.category, f.business_unit_name
        ),
        scored AS (
            SELECT *,
                   ROUND(100.0 * profit / NULLIF(revenue, 0), 2) AS margin_pct,
                   ROUND(100.0 * (revenue_last_90d - revenue_prev_90d) / NULLIF(revenue_prev_90d, 0), 2)
                       AS revenue_change_pct,
                   RANK() OVER (ORDER BY revenue DESC) AS revenue_rank
            FROM per_product
            WHERE revenue_prev_90d >= :min_prev
        )
        SELECT *, COUNT(*) OVER () AS _total
        FROM scored
        ORDER BY {order}
        LIMIT :limit OFFSET :offset
    """, params)
    total = rows[0]["_total"] if rows else 0
    for r in rows:
        r.pop("_total", None)
    return rows, total


def date_bounds_for(f: FilterParams, min_date: date, max_date: date) -> tuple[date, date]:
    return (f.start_date or min_date, f.end_date or max_date)
