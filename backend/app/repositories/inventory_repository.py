"""SQL for inventory, supplier and operational-expense analytics."""
from sqlalchemy.orm import Session

from app.repositories.base import fetch_all, fetch_one
from app.schemas.common import FilterParams


def _product_filter(f: FilterParams, alias: str = "v") -> tuple[str, dict]:
    clauses, params = ["TRUE"], {}
    if f.categories:
        clauses.append(f"{alias}.category = ANY(:categories)")
        params["categories"] = f.categories
    if f.business_units:
        clauses.append(f"{alias}.business_unit_name IN (SELECT business_unit_name FROM dim_business_unit "
                       "WHERE business_unit_code = ANY(:business_units))")
        params["business_units"] = f.business_units
    return " AND ".join(clauses), params


def summary(session: Session, f: FilterParams) -> dict:
    where, params = _product_filter(f)
    return fetch_one(session, f"""
        SELECT COUNT(*)                                                    AS skus,
               COALESCE(SUM(on_hand), 0)                                   AS units_on_hand,
               COALESCE(SUM(stock_value), 0)                               AS stock_value,
               COUNT(*) FILTER (WHERE stock_status = 'Low stock')          AS low_stock,
               COUNT(*) FILTER (WHERE stock_status = 'Out of stock')       AS out_of_stock,
               COUNT(*) FILTER (WHERE stock_status = 'Overstock')          AS overstock,
               COUNT(*) FILTER (WHERE stockout_risk = 'High')              AS high_stockout_risk,
               COALESCE(SUM(stock_value) FILTER (WHERE stock_status = 'Overstock'), 0) AS overstock_value
        FROM vw_inventory_status v
        WHERE {where}
    """, params)


STOCK_SORTS = {"days_of_cover": "days_of_cover", "stock_value": "stock_value", "on_hand": "on_hand",
               "demand": "avg_daily_demand", "product": "product_name"}


def stock_levels(session: Session, f: FilterParams, status: str | None, risk: str | None, sort: str,
                 descending: bool, limit: int, offset: int, search: str | None = None) -> tuple[list[dict], int]:
    where, params = _product_filter(f)
    if status:
        where += " AND v.stock_status = :status"
        params["status"] = status
    if risk:
        where += " AND v.stockout_risk = :risk"
        params["risk"] = risk
    if search:
        where += " AND (v.product_name ILIKE :search OR v.product_code ILIKE :search)"
        params["search"] = f"%{search}%"
    params.update({"limit": limit, "offset": offset})
    rows = fetch_all(session, f"""
        SELECT v.product_code, v.product_name, v.category, v.business_unit_name, v.supplier_name,
               v.on_hand, v.reorder_point, ROUND(v.avg_daily_demand, 2) AS avg_daily_demand,
               v.days_of_cover, v.lead_time_days, v.stock_value, v.stock_status, v.stockout_risk,
               GREATEST(CEIL(v.avg_daily_demand * (v.lead_time_days + 30)) - v.on_hand, 0)::int AS suggested_order_qty,
               COUNT(*) OVER () AS _total
        FROM vw_inventory_status v
        WHERE {where}
        ORDER BY {STOCK_SORTS[sort]} {'DESC' if descending else 'ASC'} NULLS LAST, v.product_code
        LIMIT :limit OFFSET :offset
    """, params)
    total = rows[0]["_total"] if rows else 0
    for r in rows:
        r.pop("_total", None)
    return rows, total


def turnover_by_category(session: Session, f: FilterParams) -> list[dict]:
    """Inventory turnover = COGS / average inventory value (annualised).

    COGS comes from fact_sales.cost_amount within the date range; average
    inventory value is the mean of month-end inventory values in that range.
    """
    params: dict = {}
    date_sql_sales, date_sql_bal = "TRUE", "TRUE"
    if f.start_date:
        date_sql_sales += " AND d.full_date >= :start_date"
        date_sql_bal += " AND b.year_month >= TO_CHAR(CAST(:start_date AS date), 'YYYY-MM')"
        params["start_date"] = f.start_date
    if f.end_date:
        date_sql_sales += " AND d.full_date <= :end_date"
        date_sql_bal += " AND b.year_month <= TO_CHAR(CAST(:end_date AS date), 'YYYY-MM')"
        params["end_date"] = f.end_date
    cat_sql = ""
    if f.categories:
        cat_sql = "AND p.category = ANY(:categories)"
        params["categories"] = f.categories
    if f.business_units:
        cat_sql += (" AND p.business_unit_key IN (SELECT business_unit_key FROM dim_business_unit "
                    "WHERE business_unit_code = ANY(:business_units))")
        params["business_units"] = f.business_units
    return fetch_all(session, f"""
        WITH cogs AS (
            SELECT p.category, SUM(fs.cost_amount) AS cogs,
                   COUNT(DISTINCT d.year_month) AS months
            FROM fact_sales fs
            JOIN dim_date d    ON d.date_key = fs.date_key
            JOIN dim_product p ON p.product_key = fs.product_key
            WHERE {date_sql_sales} {cat_sql}
            GROUP BY p.category
        ),
        avg_inv AS (
            SELECT b.category, AVG(b.month_value) AS avg_inventory_value
            FROM (
                SELECT b.category, b.year_month, SUM(b.closing_value) AS month_value
                FROM vw_inventory_monthly_balance b
                JOIN dim_product p ON p.product_key = b.product_key
                WHERE {date_sql_bal} {cat_sql}
                GROUP BY b.category, b.year_month
            ) b
            GROUP BY b.category
        )
        SELECT c.category, c.cogs, a.avg_inventory_value, c.months,
               ROUND((c.cogs / NULLIF(a.avg_inventory_value, 0) * 12.0 / NULLIF(c.months, 0))::numeric, 2)
                   AS annual_turnover,
               ROUND((365.0 / NULLIF(c.cogs / NULLIF(a.avg_inventory_value, 0) * 12.0 / NULLIF(c.months, 0), 0))::numeric, 1)
                   AS days_inventory_outstanding
        FROM cogs c JOIN avg_inv a USING (category)
        ORDER BY annual_turnover DESC
    """, params)


def movements_monthly(session: Session, f: FilterParams) -> list[dict]:
    params: dict = {}
    where = "TRUE"
    if f.start_date:
        where += " AND d.full_date >= :start_date"
        params["start_date"] = f.start_date
    if f.end_date:
        where += " AND d.full_date <= :end_date"
        params["end_date"] = f.end_date
    if f.categories:
        where += " AND p.category = ANY(:categories)"
        params["categories"] = f.categories
    return fetch_all(session, f"""
        SELECT DATE_TRUNC('month', d.full_date)::date AS month,
               SUM(i.quantity) FILTER (WHERE i.movement_type IN ('RECEIPT','OPENING')) AS received,
               -SUM(i.quantity) FILTER (WHERE i.movement_type = 'SHIPMENT')           AS shipped,
               SUM(i.quantity) FILTER (WHERE i.movement_type = 'RETURN')               AS returned,
               -SUM(i.quantity) FILTER (WHERE i.movement_type = 'ADJUSTMENT')          AS written_off,
               SUM(i.quantity)                                                        AS net_change
        FROM fact_inventory i
        JOIN dim_date d    ON d.date_key = i.date_key
        JOIN dim_product p ON p.product_key = i.product_key
        WHERE {where}
        GROUP BY 1 ORDER BY 1
    """, params)


def supplier_performance(session: Session) -> list[dict]:
    return fetch_all(session, """
        SELECT v.*,
               CASE WHEN v.on_time_rate_pct < 70 THEN 'Poor'
                    WHEN v.on_time_rate_pct < 85 THEN 'Watch' ELSE 'Good' END AS rating
        FROM vw_supplier_performance v
        ORDER BY on_time_rate_pct ASC
    """)


def _expense_filter(f: FilterParams) -> tuple[str, dict]:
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
        clauses.append("b.business_unit_code = ANY(:business_units)")
        params["business_units"] = f.business_units
    return " AND ".join(clauses), params


_EXPENSE_FROM = """
    FROM fact_expenses e
    JOIN dim_date d          ON d.date_key = e.date_key
    JOIN dim_region r        ON r.region_key = e.region_key
    JOIN dim_business_unit b ON b.business_unit_key = e.business_unit_key
"""


def expenses_monthly(session: Session, f: FilterParams) -> list[dict]:
    where, params = _expense_filter(f)
    return fetch_all(session, f"""
        SELECT DATE_TRUNC('month', d.full_date)::date AS month, e.expense_category AS category, SUM(e.amount) AS amount
        {_EXPENSE_FROM}
        WHERE {where}
        GROUP BY 1, 2 ORDER BY 1, 2
    """, params)


def expenses_by_region(session: Session, f: FilterParams) -> list[dict]:
    """Expenses vs revenue per region (expense-to-revenue ratio)."""
    where, params = _expense_filter(f)
    sales_where = ["TRUE"]
    if f.start_date:
        sales_where.append("s.sale_date >= :start_date")
    if f.end_date:
        sales_where.append("s.sale_date <= :end_date")
    if f.regions:
        sales_where.append("s.region_code = ANY(:regions)")
    if f.business_units:
        sales_where.append("s.business_unit_code = ANY(:business_units)")
    return fetch_all(session, f"""
        WITH exp AS (
            SELECT r.region_name, SUM(e.amount) AS expenses
            {_EXPENSE_FROM}
            WHERE {where}
            GROUP BY r.region_name
        ),
        rev AS (
            SELECT s.region_name, SUM(s.net_revenue) AS revenue, SUM(s.profit) AS gross_profit
            FROM vw_sales_enriched s WHERE {' AND '.join(sales_where)}
            GROUP BY s.region_name
        )
        SELECT exp.region_name, exp.expenses, rev.revenue, rev.gross_profit,
               ROUND(100.0 * exp.expenses / NULLIF(rev.revenue, 0), 2) AS expense_to_revenue_pct,
               rev.gross_profit - exp.expenses AS operating_profit
        FROM exp LEFT JOIN rev USING (region_name)
        ORDER BY expense_to_revenue_pct DESC NULLS LAST
    """, params)


def expenses_total(session: Session, f: FilterParams) -> float:
    where, params = _expense_filter(f)
    row = fetch_one(session, f"SELECT COALESCE(SUM(e.amount), 0) AS total {_EXPENSE_FROM} WHERE {where}", params)
    return float(row.get("total") or 0)
