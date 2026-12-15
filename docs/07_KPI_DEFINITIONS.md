# 07 · Business KPI definitions

Single source of truth: `backend/app/services/kpi_calculations.py` (formulas) and the SQL views.
DAX equivalents: `powerbi/DAX_MEASURES.md`. Tested in `tests/test_kpi_calculations.py` and
`tests/test_business_metrics.py` (API values are reconciled against independent pandas calculations).

| KPI | Definition | Notes |
|---|---|---|
| Gross sales | Σ quantity × unit price | before discounts |
| **Total revenue (net)** | Σ quantity × unit price × (1 − discount) | all revenue figures are net |
| Cost of goods sold (COGS) | Σ quantity × product unit cost | cost fixed at load time |
| **Total profit** | net revenue − COGS | gross profit (before operating expenses) |
| **Profit margin %** | profit ÷ net revenue × 100 | `None` when revenue = 0 |
| **Sales growth %** | (revenue − revenue of comparison period) ÷ comparison revenue × 100 | comparison = previous calendar year(s) when whole years are selected, otherwise the equal-length period immediately before |
| MoM growth % | (month − previous month) ÷ previous month × 100 | `LAG()` |
| YoY growth % | (month − same month last year) ÷ same month last year × 100 | |
| **Total customers** | distinct customers with ≥ 1 transaction in the period | |
| **Total transactions** | number of sales rows in the period | |
| Average order value | net revenue ÷ transactions | |
| New customers | customers whose first-ever purchase falls in the period | |
| **Repeat purchase rate %** | customers with ≥ 2 orders in period ÷ active customers × 100 | |
| **Customer retention % (monthly)** | customers active this month who were also active last month ÷ customers active last month × 100 | |
| Cohort retention % | customers of a first-purchase cohort active in month N ÷ cohort size | |
| **Customer lifetime value (estimated)** | AOV × orders per year × gross margin × expected lifespan; lifespan = 1 ÷ annual churn (capped at 5 years) | a historical estimate for prioritisation, not a prediction |
| Annual churn rate | customers active 12–24 months before the last date who did not buy in the last 12 months ÷ those customers | measured: 44.1 % on the synthetic data |
| Units on hand | Σ signed inventory movements | |
| Stock value | units on hand × unit cost | |
| Average daily demand | units sold in the last 90 days ÷ 90 | |
| Days of cover | units on hand ÷ average daily demand | |
| Stock status | Out of stock (≤ 0), Low stock (< 50 % of reorder point = below safety stock), Overstock (> 120 days of cover or no demand), else Healthy | |
| Stock-out risk | High if cover < supplier lead time; Medium if < lead time + 14 days; else Low | |
| Suggested order quantity | ⌈daily demand × (lead time + 30)⌉ − on hand | |
| **Inventory turnover (annualised)** | COGS in period ÷ average month-end inventory value × 12 ÷ months in period | DIO = 365 ÷ turnover |
| Supplier on-time rate % | receipts with delay ≤ 0 days ÷ receipts | |
| Operating expenses | Σ expense amounts | |
| Expense-to-revenue % | operating expenses ÷ net revenue | |
| Operating profit | gross profit − operating expenses | |
