-- =============================================================================
-- BizIntel reporting layer
-- -----------------------------------------------------------------------------
-- These views are the single "semantic layer" shared by the FastAPI analytics
-- endpoints and by Power BI. They demonstrate joins, CTEs, aggregations and
-- window functions. All data is SYNTHETIC.
--
-- "Reference date" = the latest sales date in the warehouse (not CURRENT_DATE)
-- so that stock/recency calculations stay meaningful on historical data.
-- =============================================================================

-- 1. Every sale with readable dimension attributes (the main analytical view)
CREATE OR REPLACE VIEW vw_sales_enriched AS
SELECT
    f.sales_key,
    f.transaction_id,
    d.full_date            AS sale_date,
    d.year,
    d.quarter,
    d.month,
    d.month_name,
    d.year_month,
    d.week_of_year,
    d.day_name,
    d.is_weekend,
    c.customer_key,
    c.customer_code,
    c.customer_name,
    c.customer_type,
    p.product_key,
    p.product_code,
    p.product_name,
    p.category,
    p.subcategory,
    r.region_code,
    r.region_name,
    b.business_unit_code,
    b.business_unit_name,
    ch.channel_code,
    ch.channel_name,
    ch.is_online,
    f.quantity,
    f.unit_price,
    f.discount_pct,
    f.gross_amount,
    f.net_revenue,
    f.cost_amount,
    f.profit
FROM fact_sales f
JOIN dim_date d            ON d.date_key = f.date_key
JOIN dim_customer c        ON c.customer_key = f.customer_key
JOIN dim_product p         ON p.product_key = f.product_key
JOIN dim_region r          ON r.region_key = f.region_key
JOIN dim_business_unit b   ON b.business_unit_key = f.business_unit_key
JOIN dim_sales_channel ch  ON ch.channel_key = f.channel_key;


-- 2. Monthly company KPIs with month-over-month and year-over-year growth
CREATE OR REPLACE VIEW vw_monthly_sales_kpis AS
WITH monthly AS (
    SELECT
        d.year_month,
        MIN(d.full_date)                   AS month_start,
        SUM(f.net_revenue)                 AS revenue,
        SUM(f.profit)                      AS profit,
        SUM(f.quantity)                    AS units,
        COUNT(*)                           AS transactions,
        COUNT(DISTINCT f.customer_key)     AS active_customers
    FROM fact_sales f
    JOIN dim_date d ON d.date_key = f.date_key
    GROUP BY d.year_month
)
SELECT
    year_month,
    month_start,
    revenue,
    profit,
    ROUND(100.0 * profit / NULLIF(revenue, 0), 2)                         AS profit_margin_pct,
    units,
    transactions,
    active_customers,
    ROUND(revenue / NULLIF(transactions, 0), 2)                           AS avg_order_value,
    LAG(revenue) OVER (ORDER BY year_month)                               AS revenue_prev_month,
    ROUND(100.0 * (revenue - LAG(revenue) OVER (ORDER BY year_month))
          / NULLIF(LAG(revenue) OVER (ORDER BY year_month), 0), 2)        AS mom_growth_pct,
    LAG(revenue, 12) OVER (ORDER BY year_month)                           AS revenue_same_month_last_year,
    ROUND(100.0 * (revenue - LAG(revenue, 12) OVER (ORDER BY year_month))
          / NULLIF(LAG(revenue, 12) OVER (ORDER BY year_month), 0), 2)    AS yoy_growth_pct,
    SUM(revenue) OVER (PARTITION BY LEFT(year_month, 4) ORDER BY year_month) AS revenue_ytd
FROM monthly;


-- 3. Region performance per month, ranked within each month
CREATE OR REPLACE VIEW vw_region_monthly_performance AS
WITH region_month AS (
    SELECT r.region_name, d.year_month,
           SUM(f.net_revenue) AS revenue,
           SUM(f.profit)      AS profit
    FROM fact_sales f
    JOIN dim_date d   ON d.date_key = f.date_key
    JOIN dim_region r ON r.region_key = f.region_key
    GROUP BY r.region_name, d.year_month
)
SELECT
    region_name,
    year_month,
    revenue,
    profit,
    RANK() OVER (PARTITION BY year_month ORDER BY revenue DESC)              AS revenue_rank,
    ROUND(100.0 * revenue / SUM(revenue) OVER (PARTITION BY year_month), 2)  AS share_of_month_pct,
    LAG(revenue, 12) OVER (PARTITION BY region_name ORDER BY year_month)     AS revenue_last_year
FROM region_month;


-- 4. Product performance with rank inside its category
CREATE OR REPLACE VIEW vw_product_performance AS
WITH product_totals AS (
    SELECT p.product_key, p.product_code, p.product_name, p.category, b.business_unit_name,
           SUM(f.quantity)    AS units_sold,
           SUM(f.net_revenue) AS revenue,
           SUM(f.profit)      AS profit,
           COUNT(*)           AS transactions
    FROM dim_product p
    JOIN dim_business_unit b ON b.business_unit_key = p.business_unit_key
    LEFT JOIN fact_sales f   ON f.product_key = p.product_key
    GROUP BY p.product_key, p.product_code, p.product_name, p.category, b.business_unit_name
)
SELECT
    *,
    ROUND(100.0 * profit / NULLIF(revenue, 0), 2)                     AS profit_margin_pct,
    RANK() OVER (PARTITION BY category ORDER BY revenue DESC NULLS LAST) AS rank_in_category,
    NTILE(4) OVER (ORDER BY revenue NULLS FIRST)                       AS revenue_quartile
FROM product_totals;


-- 5. Customer value: purchase history + stored RFM segment
CREATE OR REPLACE VIEW vw_customer_value AS
WITH history AS (
    SELECT f.customer_key,
           MIN(d.full_date)            AS first_purchase,
           MAX(d.full_date)            AS last_purchase,
           COUNT(*)                    AS orders,
           SUM(f.net_revenue)          AS revenue,
           SUM(f.profit)               AS profit
    FROM fact_sales f
    JOIN dim_date d ON d.date_key = f.date_key
    GROUP BY f.customer_key
)
SELECT c.customer_key, c.customer_code, c.customer_name, c.customer_type,
       r.region_name,
       h.first_purchase, h.last_purchase, h.orders, h.revenue, h.profit,
       ROUND(h.revenue / NULLIF(h.orders, 0), 2) AS avg_order_value,
       s.rfm_segment, s.cluster_label, s.r_score, s.f_score, s.m_score, s.estimated_clv
FROM dim_customer c
JOIN history h              ON h.customer_key = c.customer_key
LEFT JOIN dim_region r      ON r.region_key = c.region_key
LEFT JOIN customer_segment s ON s.customer_key = c.customer_key;


-- 6. Month-end inventory balance per product (running total = window SUM)
CREATE OR REPLACE VIEW vw_inventory_monthly_balance AS
WITH monthly_movement AS (
    SELECT i.product_key, d.year_month,
           SUM(i.quantity)                     AS net_change,
           SUM(i.quantity * i.unit_cost)       AS net_value_change,
           SUM(CASE WHEN i.movement_type = 'SHIPMENT' THEN -i.quantity ELSE 0 END) AS units_shipped
    FROM fact_inventory i
    JOIN dim_date d ON d.date_key = i.date_key
    GROUP BY i.product_key, d.year_month
)
SELECT
    m.product_key,
    p.product_name,
    p.category,
    m.year_month,
    m.net_change,
    m.units_shipped,
    SUM(m.net_change) OVER (PARTITION BY m.product_key ORDER BY m.year_month
                            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS closing_units,
    SUM(m.net_change) OVER (PARTITION BY m.product_key ORDER BY m.year_month
                            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) * p.unit_cost AS closing_value
FROM monthly_movement m
JOIN dim_product p ON p.product_key = m.product_key;


-- 7. Current inventory status, demand rate and stock-out risk
CREATE OR REPLACE VIEW vw_inventory_status AS
WITH ref AS (
    SELECT MAX(d.full_date) AS ref_date
    FROM fact_sales f JOIN dim_date d ON d.date_key = f.date_key
),
stock AS (
    SELECT product_key, SUM(quantity) AS on_hand
    FROM fact_inventory
    GROUP BY product_key
),
demand AS (
    SELECT f.product_key, SUM(f.quantity) / 90.0 AS avg_daily_demand
    FROM fact_sales f
    JOIN dim_date d ON d.date_key = f.date_key
    CROSS JOIN ref
    WHERE d.full_date > ref.ref_date - INTERVAL '90 days'
    GROUP BY f.product_key
),
base AS (
    SELECT p.product_key, p.product_code, p.product_name, p.category,
           b.business_unit_name,
           s.supplier_name,
           COALESCE(s.contracted_lead_time_days, 14)       AS lead_time_days,
           p.reorder_point,
           p.unit_cost,
           COALESCE(st.on_hand, 0)                          AS on_hand,
           COALESCE(dm.avg_daily_demand, 0)                 AS avg_daily_demand
    FROM dim_product p
    JOIN dim_business_unit b ON b.business_unit_key = p.business_unit_key
    LEFT JOIN dim_supplier s ON s.supplier_key = p.supplier_key
    LEFT JOIN stock st       ON st.product_key = p.product_key
    LEFT JOIN demand dm      ON dm.product_key = p.product_key
)
SELECT
    base.*,
    ROUND(on_hand * unit_cost, 2) AS stock_value,
    CASE WHEN avg_daily_demand > 0 THEN ROUND(on_hand / avg_daily_demand, 1) END AS days_of_cover,
    CASE
        WHEN on_hand <= 0 THEN 'Out of stock'
        WHEN on_hand < 0.5 * reorder_point THEN 'Low stock'  -- below safety stock
        WHEN avg_daily_demand > 0 AND on_hand / avg_daily_demand > 120 THEN 'Overstock'
        WHEN avg_daily_demand = 0 AND on_hand > 0 THEN 'Overstock'
        ELSE 'Healthy'
    END AS stock_status,
    CASE
        WHEN on_hand <= 0 THEN 'High'
        WHEN avg_daily_demand > 0 AND on_hand / avg_daily_demand < lead_time_days THEN 'High'
        WHEN avg_daily_demand > 0 AND on_hand / avg_daily_demand < lead_time_days + 14 THEN 'Medium'
        ELSE 'Low'
    END AS stockout_risk
FROM base;


-- 8. Supplier delivery performance (receipts only)
CREATE OR REPLACE VIEW vw_supplier_performance AS
SELECT
    s.supplier_code,
    s.supplier_name,
    s.country,
    s.contracted_lead_time_days,
    COUNT(*)                                                          AS deliveries,
    SUM(i.quantity)                                                   AS units_received,
    ROUND(AVG(i.delay_days)::numeric, 2)                              AS avg_delay_days,
    ROUND(100.0 * AVG(CASE WHEN i.delay_days <= 0 THEN 1 ELSE 0 END), 2) AS on_time_rate_pct,
    MAX(i.delay_days)                                                 AS worst_delay_days
FROM fact_inventory i
JOIN dim_supplier s ON s.supplier_key = i.supplier_key
WHERE i.movement_type = 'RECEIPT'
GROUP BY s.supplier_code, s.supplier_name, s.country, s.contracted_lead_time_days;


-- 9. Operational expenses by month, region, business unit and category
CREATE OR REPLACE VIEW vw_expense_monthly AS
SELECT
    d.year_month,
    r.region_name,
    b.business_unit_name,
    e.expense_category,
    SUM(e.amount) AS amount
FROM fact_expenses e
JOIN dim_date d          ON d.date_key = e.date_key
JOIN dim_region r        ON r.region_key = e.region_key
JOIN dim_business_unit b ON b.business_unit_key = e.business_unit_key
GROUP BY d.year_month, r.region_name, b.business_unit_name, e.expense_category;


-- 10. Monthly customer retention: share of last month's buyers who bought again
CREATE OR REPLACE VIEW vw_customer_retention_monthly AS
WITH active AS (
    SELECT DISTINCT f.customer_key, d.year_month
    FROM fact_sales f JOIN dim_date d ON d.date_key = f.date_key
),
months AS (
    SELECT year_month, LAG(year_month) OVER (ORDER BY year_month) AS prev_month
    FROM (SELECT DISTINCT year_month FROM active) m
)
SELECT
    m.year_month,
    (SELECT COUNT(*) FROM active a WHERE a.year_month = m.year_month)        AS active_customers,
    (SELECT COUNT(*) FROM active a WHERE a.year_month = m.prev_month)        AS prev_active_customers,
    (SELECT COUNT(*) FROM active a
       JOIN active b ON b.customer_key = a.customer_key AND b.year_month = m.prev_month
      WHERE a.year_month = m.year_month)                                     AS retained_customers
FROM months m;
