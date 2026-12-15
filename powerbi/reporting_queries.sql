-- =============================================================================
-- Analytical queries for BI tools / ad-hoc analysis (all data is SYNTHETIC)
-- Paste into psql, or Power BI: Get data -> PostgreSQL -> Advanced options -> SQL statement
-- =============================================================================

-- 1. Year-over-year growth by region and quarter (CTE + LAG window)
WITH q AS (
    SELECT region_name, year, quarter, SUM(net_revenue) AS revenue
    FROM vw_sales_enriched
    GROUP BY region_name, year, quarter
)
SELECT region_name, year, quarter, revenue,
       LAG(revenue) OVER (PARTITION BY region_name, quarter ORDER BY year) AS revenue_last_year,
       ROUND(100.0 * (revenue - LAG(revenue) OVER (PARTITION BY region_name, quarter ORDER BY year))
             / NULLIF(LAG(revenue) OVER (PARTITION BY region_name, quarter ORDER BY year), 0), 2) AS yoy_pct
FROM q
ORDER BY region_name, year, quarter;

-- 2. Top 3 products per category by profit (ROW_NUMBER)
SELECT * FROM (
    SELECT category, product_name, SUM(profit) AS profit, SUM(net_revenue) AS revenue,
           ROW_NUMBER() OVER (PARTITION BY category ORDER BY SUM(profit) DESC) AS rn
    FROM vw_sales_enriched GROUP BY category, product_name
) ranked
WHERE rn <= 3
ORDER BY category, rn;

-- 3. Pareto: cumulative share of revenue by customer (running SUM)
WITH c AS (
    SELECT customer_key, SUM(net_revenue) AS revenue FROM fact_sales GROUP BY customer_key
)
SELECT customer_key, revenue,
       ROUND(100.0 * SUM(revenue) OVER (ORDER BY revenue DESC ROWS UNBOUNDED PRECEDING)
             / SUM(revenue) OVER (), 2) AS cumulative_revenue_pct,
       ROUND(100.0 * ROW_NUMBER() OVER (ORDER BY revenue DESC) / COUNT(*) OVER (), 2) AS customer_percentile
FROM c
ORDER BY revenue DESC;

-- 4. 3-month moving average of revenue (window frame)
SELECT year_month, revenue,
       ROUND(AVG(revenue) OVER (ORDER BY year_month ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 2) AS revenue_3m_avg
FROM vw_monthly_sales_kpis
ORDER BY year_month;

-- 5. Operating profit by region and month (join of two facts through shared dimensions)
WITH rev AS (
    SELECT region_name, year_month, SUM(profit) AS gross_profit, SUM(net_revenue) AS revenue
    FROM vw_sales_enriched GROUP BY 1, 2
), exp AS (
    SELECT region_name, year_month, SUM(amount) AS expenses FROM vw_expense_monthly GROUP BY 1, 2
)
SELECT rev.region_name, rev.year_month, rev.revenue, rev.gross_profit, exp.expenses,
       rev.gross_profit - exp.expenses AS operating_profit,
       ROUND(100.0 * exp.expenses / NULLIF(rev.revenue, 0), 2) AS expense_ratio_pct
FROM rev JOIN exp USING (region_name, year_month)
ORDER BY rev.region_name, rev.year_month;

-- 6. Products at risk of stock-out with suggested order quantity
SELECT product_name, category, supplier_name, on_hand, ROUND(avg_daily_demand, 2) AS daily_demand,
       days_of_cover, lead_time_days,
       GREATEST(CEIL(avg_daily_demand * (lead_time_days + 30)) - on_hand, 0) AS suggested_order_qty
FROM vw_inventory_status
WHERE stockout_risk = 'High'
ORDER BY days_of_cover NULLS FIRST;

-- 7. Customer value by RFM segment
SELECT rfm_segment, COUNT(*) AS customers, ROUND(SUM(monetary)::numeric, 0) AS revenue,
       ROUND(AVG(estimated_clv)::numeric, 0) AS avg_clv
FROM customer_segment GROUP BY rfm_segment ORDER BY revenue DESC;
