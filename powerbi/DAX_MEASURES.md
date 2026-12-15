# DAX measures

Each measure mirrors a KPI defined in [`docs/07_KPI_DEFINITIONS.md`](../docs/07_KPI_DEFINITIONS.md)
and implemented in `backend/app/services/kpi_calculations.py`, so Power BI and the web dashboard agree.
Assumes the star schema described in `CONNECTING_POWER_BI.md`, with `dim_date` marked as the date table.

## Sales & profitability
```dax
Total Revenue = SUM ( fact_sales[net_revenue] )                       -- format: ₹ #,0
Gross Sales   = SUM ( fact_sales[gross_amount] )
Total Cost    = SUM ( fact_sales[cost_amount] )
Total Profit  = SUM ( fact_sales[profit] )
Units Sold    = SUM ( fact_sales[quantity] )
Transactions  = COUNTROWS ( fact_sales )
Average Order Value = DIVIDE ( [Total Revenue], [Transactions] )

Profit Margin % = DIVIDE ( [Total Profit], [Total Revenue] )          -- format: 0.0%
Discount Rate % = 1 - DIVIDE ( [Total Revenue], [Gross Sales] )
```

## Growth
```dax
Revenue PY = CALCULATE ( [Total Revenue], SAMEPERIODLASTYEAR ( dim_date[full_date] ) )
Sales Growth YoY % = DIVIDE ( [Total Revenue] - [Revenue PY], [Revenue PY] )

Revenue PM = CALCULATE ( [Total Revenue], DATEADD ( dim_date[full_date], -1, MONTH ) )
Sales Growth MoM % = DIVIDE ( [Total Revenue] - [Revenue PM], [Revenue PM] )

Revenue YTD = TOTALYTD ( [Total Revenue], dim_date[full_date] )

-- "Previous equal-length period" growth, matching the API's executive KPI card
Revenue Previous Period =
VAR FirstDay = MIN ( dim_date[full_date] )
VAR LastDay  = MAX ( dim_date[full_date] )
VAR Days     = DATEDIFF ( FirstDay, LastDay, DAY ) + 1
RETURN
    CALCULATE ( [Total Revenue],
        DATESBETWEEN ( dim_date[full_date], FirstDay - Days, FirstDay - 1 ) )
Sales Growth vs Previous Period % = DIVIDE ( [Total Revenue] - [Revenue Previous Period], [Revenue Previous Period] )
```
*Note:* for a selected whole calendar year the API compares with the previous calendar year, which
`SAMEPERIODLASTYEAR` reproduces exactly.

## Customers
```dax
Active Customers = DISTINCTCOUNT ( fact_sales[customer_key] )

Repeat Customers =
COUNTROWS (
    FILTER ( VALUES ( fact_sales[customer_key] ),
             CALCULATE ( COUNTROWS ( fact_sales ) ) >= 2 ) )
Repeat Purchase Rate % = DIVIDE ( [Repeat Customers], [Active Customers] )

-- Customer retention: share of last month's customers who bought again this month
Customers Previous Month =
CALCULATE ( [Active Customers], DATEADD ( dim_date[full_date], -1, MONTH ) )

Retained Customers =
VAR CurrentCustomers = VALUES ( fact_sales[customer_key] )
VAR PreviousCustomers =
    CALCULATETABLE ( VALUES ( fact_sales[customer_key] ), DATEADD ( dim_date[full_date], -1, MONTH ) )
RETURN COUNTROWS ( INTERSECT ( CurrentCustomers, PreviousCustomers ) )

Customer Retention % = DIVIDE ( [Retained Customers], [Customers Previous Month] )   -- use at month grain

Average Estimated CLV = AVERAGE ( customer_segment[estimated_clv] )
```

## Inventory & operations
```dax
Units On Hand = SUM ( fact_inventory[quantity] )   -- signed movements: receipts +, shipments -

Stock Value = SUMX ( fact_inventory, fact_inventory[quantity] * fact_inventory[unit_cost] )

-- Month-end inventory value, then averaged over the months in context
Closing Stock Value =
CALCULATE ( [Stock Value], FILTER ( ALL ( dim_date ), dim_date[full_date] <= MAX ( dim_date[full_date] ) ) )

Average Inventory Value =
AVERAGEX ( VALUES ( dim_date[year_month] ), [Closing Stock Value] )

Months In Context = DISTINCTCOUNT ( dim_date[year_month] )

-- Annualised inventory turnover = COGS / average inventory x (12 / months)
Inventory Turnover =
DIVIDE ( [Total Cost], [Average Inventory Value] ) * DIVIDE ( 12, [Months In Context] )
Days Inventory Outstanding = DIVIDE ( 365, [Inventory Turnover] )

Operating Expenses = SUM ( fact_expenses[amount] )
Expense to Revenue % = DIVIDE ( [Operating Expenses], [Total Revenue] )
Operating Profit = [Total Profit] - [Operating Expenses]

Supplier On-Time % =
DIVIDE (
    CALCULATE ( COUNTROWS ( fact_inventory ), fact_inventory[movement_type] = "RECEIPT", fact_inventory[delay_days] <= 0 ),
    CALCULATE ( COUNTROWS ( fact_inventory ), fact_inventory[movement_type] = "RECEIPT" ) )
```

## Validation tips
* Put `[Total Revenue]`, `[Profit Margin %]` and `[Sales Growth YoY %]` in a table by `dim_date[year]`
  and compare with `SELECT * FROM vw_monthly_sales_kpis` aggregated by year.
* `Inventory Turnover` by category should match `GET /api/v1/inventory/turnover` for the same dates.
