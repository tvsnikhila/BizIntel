"""SQL for customer analytics: repeat purchase, retention, cohorts, RFM, CLV."""
from sqlalchemy.orm import Session

from app.repositories.base import fetch_all, fetch_one, sales_filter
from app.schemas.common import FilterParams


def summary(session: Session, f: FilterParams) -> dict:
    where, params = sales_filter(f)
    return fetch_one(session, f"""
        WITH filtered AS (SELECT s.* FROM vw_sales_enriched s WHERE {where}),
        per_customer AS (
            SELECT customer_key, COUNT(*) AS orders, SUM(net_revenue) AS revenue
            FROM filtered GROUP BY customer_key
        ),
        first_ever AS (  -- first purchase across ALL history, to identify new customers
            SELECT f.customer_key, MIN(d.full_date) AS first_purchase
            FROM fact_sales f JOIN dim_date d ON d.date_key = f.date_key
            GROUP BY f.customer_key
        ),
        bounds AS (SELECT MIN(sale_date) AS lo, MAX(sale_date) AS hi FROM filtered)
        SELECT
            (SELECT COUNT(*) FROM per_customer)                                         AS active_customers,
            (SELECT COUNT(*) FROM per_customer WHERE orders >= 2)                       AS repeat_customers,
            ROUND(100.0 * (SELECT COUNT(*) FROM per_customer WHERE orders >= 2)
                  / NULLIF((SELECT COUNT(*) FROM per_customer), 0), 2)                  AS repeat_purchase_rate_pct,
            ROUND((SELECT AVG(orders) FROM per_customer), 2)                            AS avg_orders_per_customer,
            ROUND((SELECT AVG(revenue) FROM per_customer)::numeric, 2)                  AS avg_revenue_per_customer,
            (SELECT COUNT(*) FROM per_customer pc JOIN first_ever fe USING (customer_key), bounds
              WHERE fe.first_purchase BETWEEN bounds.lo AND bounds.hi)                  AS new_customers,
            (SELECT ROUND(AVG(cs.estimated_clv)::numeric, 2) FROM customer_segment cs
              JOIN per_customer pc USING (customer_key))                                AS avg_estimated_clv
    """, params)


def retention_monthly(session: Session, f: FilterParams) -> list[dict]:
    """Month-over-month retention: % of last month's buyers who bought again this month."""
    where, params = sales_filter(f)
    return fetch_all(session, f"""
        WITH active AS (
            SELECT DISTINCT s.customer_key, DATE_TRUNC('month', s.sale_date)::date AS month
            FROM vw_sales_enriched s WHERE {where}
        ),
        flagged AS (  -- previous active month of the same customer (window function)
            SELECT customer_key, month,
                   LAG(month) OVER (PARTITION BY customer_key ORDER BY month) AS prev_active_month
            FROM active
        ),
        counts AS (
            SELECT month,
                   COUNT(*) AS active_customers,
                   COUNT(*) FILTER (WHERE prev_active_month = (month - INTERVAL '1 month')::date) AS retained_customers
            FROM flagged
            GROUP BY month
        )
        SELECT month, active_customers, retained_customers,
               LAG(active_customers) OVER (ORDER BY month) AS prev_active_customers,
               ROUND(100.0 * retained_customers / NULLIF(LAG(active_customers) OVER (ORDER BY month), 0), 2)
                   AS retention_rate_pct
        FROM counts
        ORDER BY month
    """, params)


def cohorts(session: Session, f: FilterParams, max_cohorts: int = 12, max_months: int = 12) -> list[dict]:
    """Classic cohort table: customers grouped by first-purchase month."""
    where, params = sales_filter(f)
    params.update({"max_cohorts": max_cohorts, "max_months": max_months})
    return fetch_all(session, f"""
        WITH activity AS (
            SELECT DISTINCT s.customer_key, DATE_TRUNC('month', s.sale_date)::date AS month
            FROM vw_sales_enriched s WHERE {where}
        ),
        first_month AS (
            SELECT customer_key, MIN(month) AS cohort FROM activity GROUP BY customer_key
        ),
        cohort_list AS (
            SELECT cohort FROM (SELECT DISTINCT cohort FROM first_month) c
            ORDER BY cohort DESC LIMIT :max_cohorts
        ),
        joined AS (
            SELECT fm.cohort,
                   (EXTRACT(YEAR FROM age(a.month, fm.cohort)) * 12
                    + EXTRACT(MONTH FROM age(a.month, fm.cohort)))::int AS month_index,
                   a.customer_key
            FROM activity a
            JOIN first_month fm USING (customer_key)
            WHERE fm.cohort IN (SELECT cohort FROM cohort_list)
        ),
        sizes AS (SELECT cohort, COUNT(DISTINCT customer_key) AS cohort_size FROM joined
                  WHERE month_index = 0 GROUP BY cohort)
        SELECT j.cohort, j.month_index, COUNT(DISTINCT j.customer_key) AS customers, sz.cohort_size,
               ROUND(100.0 * COUNT(DISTINCT j.customer_key) / sz.cohort_size, 1) AS retention_pct
        FROM joined j JOIN sizes sz USING (cohort)
        WHERE j.month_index <= :max_months
        GROUP BY j.cohort, j.month_index, sz.cohort_size
        ORDER BY j.cohort, j.month_index
    """, params)


def segment_summary(session: Session, f: FilterParams) -> list[dict]:
    where, params = sales_filter(f)
    return fetch_all(session, f"""
        WITH spend AS (
            SELECT s.customer_key, SUM(s.net_revenue) AS revenue, COUNT(*) AS orders
            FROM vw_sales_enriched s WHERE {where} GROUP BY s.customer_key
        )
        SELECT cs.rfm_segment AS segment,
               COUNT(*)                              AS customers,
               SUM(sp.revenue)                       AS revenue,
               ROUND(AVG(cs.estimated_clv)::numeric, 2) AS avg_clv,
               ROUND(AVG(cs.recency_days)::numeric, 1)  AS avg_recency_days,
               ROUND(AVG(cs.frequency)::numeric, 2)     AS avg_frequency,
               ROUND(AVG(cs.monetary)::numeric, 2)      AS avg_monetary,
               ROUND(100.0 * SUM(sp.revenue) / NULLIF(SUM(SUM(sp.revenue)) OVER (), 0), 2) AS revenue_share_pct
        FROM customer_segment cs
        JOIN spend sp USING (customer_key)
        GROUP BY cs.rfm_segment
        ORDER BY revenue DESC
    """, params)


def cluster_summary(session: Session) -> list[dict]:
    return fetch_all(session, """
        SELECT cluster_id, cluster_label, COUNT(*) AS customers,
               ROUND(AVG(recency_days)::numeric, 1) AS avg_recency_days,
               ROUND(AVG(frequency)::numeric, 2)    AS avg_frequency,
               ROUND(AVG(monetary)::numeric, 2)     AS avg_monetary,
               ROUND(AVG(estimated_clv)::numeric, 2) AS avg_clv
        FROM customer_segment
        WHERE cluster_id IS NOT NULL
        GROUP BY cluster_id, cluster_label
        ORDER BY avg_monetary DESC
    """)


def rfm_grid(session: Session) -> list[dict]:
    return fetch_all(session, """
        SELECT r_score, f_score, COUNT(*) AS customers, ROUND(AVG(monetary)::numeric, 2) AS avg_monetary
        FROM customer_segment GROUP BY r_score, f_score ORDER BY r_score, f_score
    """)


TOP_SORTS = {"revenue": "revenue", "orders": "orders", "clv": "estimated_clv", "profit": "profit"}


def top_customers(session: Session, f: FilterParams, sort: str, limit: int, offset: int,
                  segment: str | None = None) -> tuple[list[dict], int]:
    where, params = sales_filter(f)
    params.update({"limit": limit, "offset": offset})
    seg_sql = ""
    if segment:
        seg_sql = "AND cs.rfm_segment = :segment"
        params["segment"] = segment
    rows = fetch_all(session, f"""
        WITH spend AS (
            SELECT s.customer_key, s.customer_code, s.customer_name, s.customer_type,
                   SUM(s.net_revenue) AS revenue, SUM(s.profit) AS profit, COUNT(*) AS orders,
                   MIN(s.sale_date) AS first_purchase, MAX(s.sale_date) AS last_purchase
            FROM vw_sales_enriched s WHERE {where}
            GROUP BY s.customer_key, s.customer_code, s.customer_name, s.customer_type
        )
        SELECT sp.*, ROUND(sp.revenue / NULLIF(sp.orders, 0), 2) AS avg_order_value,
               r.region_name, cs.rfm_segment, cs.cluster_label, cs.estimated_clv,
               COUNT(*) OVER () AS _total
        FROM spend sp
        JOIN dim_customer c ON c.customer_key = sp.customer_key
        LEFT JOIN dim_region r ON r.region_key = c.region_key
        LEFT JOIN customer_segment cs ON cs.customer_key = sp.customer_key
        WHERE TRUE {seg_sql}
        ORDER BY {TOP_SORTS[sort]} DESC NULLS LAST
        LIMIT :limit OFFSET :offset
    """, params)
    total = rows[0]["_total"] if rows else 0
    for r in rows:
        r.pop("_total", None)
    return rows, total


def behavior(session: Session, f: FilterParams) -> dict:
    where, params = sales_filter(f)
    by_weekday = fetch_all(session, f"""
        SELECT EXTRACT(ISODOW FROM s.sale_date)::int AS day_number, s.day_name,
               COUNT(*) AS transactions, SUM(s.net_revenue) AS revenue,
               ROUND(AVG(s.net_revenue)::numeric, 2) AS avg_order_value
        FROM vw_sales_enriched s WHERE {where}
        GROUP BY 1, 2 ORDER BY 1
    """, params)
    by_type_channel = fetch_all(session, f"""
        SELECT s.customer_type, s.channel_name, COUNT(*) AS transactions, SUM(s.net_revenue) AS revenue
        FROM vw_sales_enriched s WHERE {where}
        GROUP BY 1, 2 ORDER BY 1, 2
    """, params)
    gaps = fetch_one(session, f"""
        WITH ordered AS (
            SELECT s.customer_key, s.sale_date,
                   s.sale_date - LAG(s.sale_date) OVER (PARTITION BY s.customer_key ORDER BY s.sale_date) AS gap
            FROM vw_sales_enriched s WHERE {where}
        )
        SELECT ROUND(AVG(gap)::numeric, 1) AS avg_days_between_purchases,
               PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY gap) AS median_days_between_purchases
        FROM ordered WHERE gap IS NOT NULL
    """, params)
    basket = fetch_all(session, f"""
        SELECT CASE WHEN s.quantity = 1 THEN '1' WHEN s.quantity = 2 THEN '2'
                    WHEN s.quantity <= 5 THEN '3-5' WHEN s.quantity <= 10 THEN '6-10' ELSE '10+' END AS basket_size,
               MIN(s.quantity) AS sort_key, COUNT(*) AS transactions
        FROM vw_sales_enriched s WHERE {where}
        GROUP BY 1 ORDER BY 2
    """, params)
    return {"by_weekday": by_weekday, "by_type_channel": by_type_channel, "purchase_gaps": gaps,
            "basket_sizes": basket}
