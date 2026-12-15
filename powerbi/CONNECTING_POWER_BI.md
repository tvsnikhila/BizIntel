# Connecting Power BI Desktop to BizIntel (PostgreSQL)

## 1. Prerequisites
* Windows with **Power BI Desktop** (free, Microsoft Store).
* BizIntel running locally (`docker compose up --build`). The `db` service publishes PostgreSQL on
  `localhost:5432` (`POSTGRES_PORT` in `.env`).
* Recent Power BI Desktop versions include the PostgreSQL connector (Npgsql). If you get a
  "provider not registered" error, install the Npgsql version listed in Microsoft's documentation for
  your Power BI build.

## 2. Use the read-only reporting login
On first start, `db/init/01_reporting_role.sh` creates a **read-only** role
(`REPORTING_DB_USER` / `REPORTING_DB_PASSWORD` from `.env`). It can `SELECT` every table and view but
cannot change data - least-privilege access for BI tools. Never use the application owner account in Power BI.

If you created the database before this script existed, run once as the owner:
```sql
CREATE ROLE bizintel_reporting LOGIN PASSWORD '<choose-one>';
GRANT CONNECT ON DATABASE bizintel TO bizintel_reporting;
GRANT USAGE ON SCHEMA public TO bizintel_reporting;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO bizintel_reporting;   -- includes views
```

## 3. Connect
1. **Home → Get data → More… → PostgreSQL database → Connect.**
2. Server: `localhost:5432` · Database: `bizintel` · Data connectivity mode: **Import** (fast for
   ~50k rows; choose *DirectQuery* only if you need live data).
3. Credentials: **Database** tab → the reporting user and password.
4. If prompted about encryption, choose to connect without encryption for a local demo (enable SSL in production).

## 4. Choose tables (the star schema)
Select these objects in the Navigator:

| Object | Role in the model |
|---|---|
| `fact_sales`, `fact_inventory`, `fact_expenses` | Fact tables |
| `dim_date`, `dim_customer`, `dim_product`, `dim_region`, `dim_business_unit`, `dim_sales_channel`, `dim_supplier` | Dimensions |
| `customer_segment` | RFM segment / cluster / CLV per customer (1:1 with `dim_customer`) |
| `vw_inventory_status`, `vw_supplier_performance`, `forecast_result`, `model_evaluation`, `recommendation`, `anomaly` | Ready-made analytical outputs |

Optional: `vw_sales_enriched` is a flat, denormalised version of sales - handy for quick exploration,
but for a proper model prefer the star schema above.

## 5. Relationships (Model view)
Power BI usually detects these from the foreign keys; verify each is **many-to-one, single direction**:

| From (many) | To (one) |
|---|---|
| `fact_sales[date_key]` | `dim_date[date_key]` |
| `fact_sales[customer_key]` | `dim_customer[customer_key]` |
| `fact_sales[product_key]` | `dim_product[product_key]` |
| `fact_sales[region_key]` | `dim_region[region_key]` |
| `fact_sales[business_unit_key]` | `dim_business_unit[business_unit_key]` |
| `fact_sales[channel_key]` | `dim_sales_channel[channel_key]` |
| `fact_inventory[date_key]` → `dim_date`, `fact_inventory[product_key]` → `dim_product`, `fact_inventory[supplier_key]` → `dim_supplier` | |
| `fact_expenses[date_key]` → `dim_date`, `[region_key]` → `dim_region`, `[business_unit_key]` → `dim_business_unit` | |
| `customer_segment[customer_key]` | `dim_customer[customer_key]` (one-to-one) |

Then: select `dim_date` → **Mark as date table** (column `full_date`). Sort `dim_date[month_name]` by
`dim_date[month]`. Hide the surrogate-key columns from report view.

## 6. Measures
Create a blank table named `_Measures` (Enter data → OK) and add the measures from
[`DAX_MEASURES.md`](DAX_MEASURES.md). Set format strings (currency ₹ / percentage) as noted.

## 7. Suggested report pages
| Page | Visuals |
|---|---|
| Executive | Cards: Total Revenue, Total Profit, Profit Margin %, Sales Growth YoY %, Active Customers. Line: Revenue & Profit by `year_month`. Bars: Revenue by business unit and region. Slicers: date range, region, business unit, category, channel |
| Sales | Matrix region × category with Revenue, Margin %, YoY %; decomposition tree on Revenue (region → business unit → category → product) for drill-down |
| Customers | Bar: customers & revenue by `customer_segment[rfm_segment]`; table of top customers with Est. CLV; line: Customer Retention % |
| Inventory | Table from `vw_inventory_status` with conditional formatting on `stockout_risk`; bar: Inventory Turnover by category; supplier on-time % from `vw_supplier_performance` |
| Forecast | Line from `forecast_result` (filter `forecast_type`, `scope_type`, `scope_value`): `actual` vs `predicted` with `lower_bound`/`upper_bound` as error bars |

## 8. Refresh
*Import* mode: **Home → Refresh** after each ETL run. In Power BI Service you would need an on-premises
data gateway to reach a local PostgreSQL - out of scope for this local project.

## 9. Check the numbers
For the default period (2025-01-01 to 2025-12-31) the Power BI cards should equal the React Executive
Overview (the API runs the same SQL views). A quick way to verify in Power BI is a card with
`[Total Revenue]` filtered to 2025, compared with `GET /api/v1/executive/kpis?start_date=2025-01-01&end_date=2025-12-31`.
