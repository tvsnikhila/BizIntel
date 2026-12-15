# 04 · Database design (star schema)

## 1. ER diagram
```mermaid
erDiagram
    DIM_DATE ||--o{ FACT_SALES : date_key
    DIM_CUSTOMER ||--o{ FACT_SALES : customer_key
    DIM_PRODUCT ||--o{ FACT_SALES : product_key
    DIM_REGION ||--o{ FACT_SALES : region_key
    DIM_BUSINESS_UNIT ||--o{ FACT_SALES : business_unit_key
    DIM_SALES_CHANNEL ||--o{ FACT_SALES : channel_key
    DIM_DATE ||--o{ FACT_INVENTORY : date_key
    DIM_PRODUCT ||--o{ FACT_INVENTORY : product_key
    DIM_SUPPLIER ||--o{ FACT_INVENTORY : supplier_key
    DIM_DATE ||--o{ FACT_EXPENSES : date_key
    DIM_REGION ||--o{ FACT_EXPENSES : region_key
    DIM_BUSINESS_UNIT ||--o{ FACT_EXPENSES : business_unit_key
    DIM_BUSINESS_UNIT ||--o{ DIM_PRODUCT : business_unit_key
    DIM_SUPPLIER ||--o{ DIM_PRODUCT : supplier_key
    DIM_REGION ||--o{ DIM_CUSTOMER : region_key
    DIM_CUSTOMER ||--o| CUSTOMER_SEGMENT : customer_key

    FACT_SALES {
        bigint sales_key PK
        varchar transaction_id UK "natural key"
        int date_key FK
        int customer_key FK
        int product_key FK
        int region_key FK
        int business_unit_key FK
        int channel_key FK
        int quantity "CHECK > 0"
        numeric unit_price "CHECK > 0"
        numeric discount_pct "0 <= x < 1"
        numeric gross_amount
        numeric net_revenue
        numeric cost_amount
        numeric profit
        int etl_run_id FK
    }
    FACT_INVENTORY {
        bigint inventory_key PK
        varchar movement_id UK
        int date_key FK
        int product_key FK
        int supplier_key FK
        varchar movement_type "RECEIPT|SHIPMENT|ADJUSTMENT|RETURN|OPENING"
        int quantity "signed, <> 0"
        numeric unit_cost
        date expected_date
        int delay_days
    }
    FACT_EXPENSES {
        bigint expense_key PK
        varchar expense_id UK
        int date_key FK
        int region_key FK
        int business_unit_key FK
        varchar expense_category
        numeric amount "CHECK > 0"
    }
    DIM_DATE {
        int date_key PK "YYYYMMDD"
        date full_date UK
        smallint year
        smallint quarter
        smallint month
        varchar year_month
        smallint week_of_year
        smallint day_of_week
        bool is_weekend
    }
    DIM_CUSTOMER {
        int customer_key PK
        varchar customer_code UK
        varchar customer_name
        varchar customer_type
        int region_key FK
        date signup_date
    }
    DIM_PRODUCT {
        int product_key PK
        varchar product_code UK
        varchar product_name
        varchar category
        varchar subcategory
        int business_unit_key FK
        int supplier_key FK
        numeric list_price
        numeric unit_cost
        int reorder_point
    }
    DIM_REGION {
        int region_key PK
        varchar region_code UK
        varchar region_name
    }
    DIM_BUSINESS_UNIT {
        int business_unit_key PK
        varchar business_unit_code UK
        varchar business_unit_name
    }
    DIM_SALES_CHANNEL {
        int channel_key PK
        varchar channel_code UK
        varchar channel_name
        bool is_online
    }
    DIM_SUPPLIER {
        int supplier_key PK
        varchar supplier_code UK
        varchar supplier_name
        int contracted_lead_time_days
    }
    CUSTOMER_SEGMENT {
        int customer_key PK
        int r_score
        int f_score
        int m_score
        varchar rfm_segment
        varchar cluster_label
        float estimated_clv
    }
```

Operational tables (not part of the star): `app_user`, `uploaded_file`, `etl_run`, `etl_file_result`,
`etl_rejected_record`, `etl_log`, `analytics_run`, `forecast_result`, `model_evaluation`, `anomaly`,
`recommendation`, `report_run`.

## 2. Design decisions
* **Grain.** `fact_sales`: one row per transaction line. `fact_inventory`: one row per stock movement
  (weekly aggregated shipments, receipts, returns, adjustments) at the central distribution centre.
  `fact_expenses`: one row per expense entry (monthly per region × BU × category).
* **Surrogate keys** (`*_key`) on dimensions keep facts small and decouple them from source codes;
  **natural keys** (`transaction_id`, `product_code`, …) are `UNIQUE` and drive idempotent loading.
* **`dim_date` key = YYYYMMDD** – readable and sortable; populated automatically by the ETL for every date it sees.
* **`business_unit_key` is stored on `fact_sales`** (derivable from the product) to make the most common
  filter a direct join – a deliberate denormalisation typical of star schemas.
* **Measures are stored pre-computed** (`gross_amount`, `net_revenue`, `cost_amount`, `profit`) using the
  product's unit cost at load time, so history does not change if a cost is later updated.
* **SCD type 1** for dimensions (latest attributes overwrite) – adequate for this scope; type 2 is a listed enhancement.
* **Constraints** enforce business rules at the database level too (positive quantity/price, discount
  range, allowed movement types and roles, positive expense amounts, valid months/quarters).

## 3. Indexes
| Index | Supports |
|---|---|
| `ix_fact_sales_date`, `ix_fact_sales_region_date` | date-range and region filters (the most common dashboard queries) |
| `ix_fact_sales_customer`, `ix_fact_sales_product`, `ix_fact_sales_bu`, `ix_fact_sales_channel` | joins and filters on each dimension |
| `ix_fact_inventory_product_date`, `ix_fact_inventory_type` | running stock per product; receipts-only supplier analysis |
| `ix_fact_expenses_date`, `ix_fact_expenses_region_bu` | expense filters |
| `dim_product.category`, `dim_date.year_month`, unique natural keys | filtering, grouping, loading |

## 4. Reporting views (`backend/app/sql/reporting_views.sql`, migration `0002`)
| View | Techniques | Used by |
|---|---|---|
| `vw_sales_enriched` | 6-way join of fact + dimensions | almost every sales/customer query, reports, Power BI |
| `vw_monthly_sales_kpis` | CTE, `LAG()` (1 and 12 months), running `SUM() OVER (PARTITION BY year)` | Power BI, tests |
| `vw_region_monthly_performance` | `RANK()`, share of month via `SUM() OVER (PARTITION BY ...)` | Power BI |
| `vw_product_performance` | `RANK()` within category, `NTILE(4)` | low-margin rule, Power BI |
| `vw_customer_value` | CTE + join to stored RFM segment | Power BI |
| `vw_inventory_monthly_balance` | running total `SUM() OVER (... ROWS UNBOUNDED PRECEDING)` | inventory turnover |
| `vw_inventory_status` | multi-CTE: stock, 90-day demand, cover, `CASE` status & risk | stock page, replenishment rule |
| `vw_supplier_performance` | conditional aggregation | supplier page/rule |
| `vw_expense_monthly` | aggregation over 4 joins | Power BI |
| `vw_customer_retention_monthly` | correlated sub-queries | Power BI |

Other window-function queries live in the repositories, e.g. monthly MoM/YoY growth (`LAG`), retention
(`LAG(month) OVER (PARTITION BY customer)`), cohort analysis, product momentum (`RANK`, `COUNT(*) OVER ()`
for pagination totals). See `powerbi/reporting_queries.sql` for more examples (`ROW_NUMBER`, Pareto running share, moving average).

## 5. Migrations
```
alembic upgrade head      # apply (done automatically by the Docker entrypoint)
alembic downgrade -1      # roll back the views
alembic history
```
`0001_initial_schema.py` was generated with `alembic revision --autogenerate` from the SQLAlchemy models and
reviewed; `0002_reporting_views.py` executes the views SQL file and drops the views on downgrade.

## 6. Row counts after seeding (measured)
| Table | Rows |
|---|---:|
| fact_sales | 49,624 |
| fact_inventory | 21,095 |
| fact_expenses | 3,594 |
| dim_customer | 8,000 |
| dim_product | 240 |
| dim_date | 731 |
| dim_supplier / dim_region / dim_business_unit / dim_sales_channel | 15 / 5 / 5 / 4 |
| customer_segment (customers with ≥1 purchase) | 6,158 |
