# 01 · Project overview & Business Requirements Document (BRD)

## 1. Project overview
**BizIntel** is an end-to-end business intelligence platform for *Meridian Retail*, a **fictional**
multi-region Indian retailer. It ingests messy operational files, cleans and validates them, loads a
star-schema warehouse in PostgreSQL, and delivers interactive dashboards, forecasts, anomaly alerts and
explainable recommendations through a FastAPI backend and a React frontend. All data is **synthetic**.

## 2. Business problem statement
Meridian Retail sells through 4 channels (retail stores, online store, mobile app, marketplace) in 5
regions and 5 business units. Today:

| Pain point | Consequence |
|---|---|
| Sales, customer, inventory and expense data live in separate CSV/Excel exports | Monthly reporting is a manual copy-paste exercise; figures differ between teams |
| Files contain duplicates, inconsistent formats, missing values and invalid records | Reports are wrong or need manual cleaning every time |
| No single view of performance by region, business unit, category and channel | Declining regions and unprofitable products are noticed late |
| Inventory is checked reactively | Stock-outs on fast movers, cash tied up in overstock |
| No forecasting or anomaly monitoring | Planning relies on gut feel; cost spikes go unnoticed |

## 3. Business objectives
| ID | Objective | Success measure (how it is verified) |
|---|---|---|
| BO-1 | One trusted source of truth for sales, customers, inventory and expenses | All dashboards/reports read the same warehouse views; KPI tests reconcile API values with independent calculations |
| BO-2 | Automate data preparation | Files are cleaned, validated and loaded without manual steps; quality metrics are recorded for every run |
| BO-3 | Faster reporting | Report generation time measured against a spreadsheet-style baseline (`docs/IMPACT_REPORT.md`) |
| BO-4 | Identify problems early | Alerts, anomalies and rule-based recommendations surface declining regions, low margins, stock risks and cost spikes |
| BO-5 | Support planning | Weekly sales and demand forecasts with honest accuracy metrics vs a baseline |
| BO-6 | Control access to data | Role-based access for administrators, analysts and managers |

## 4. Scope
**In scope:** synthetic data generation; CSV/Excel upload; automated ETL with quality reporting;
PostgreSQL star schema; REST API; React dashboard (8 pages + user admin); forecasting, segmentation,
anomaly detection; recommendations; report export (CSV/Excel); JWT auth with RBAC; tests; Docker; CI;
Power BI reporting layer and documentation.

**Out of scope:** real customer data, cloud deployment, payment or POS integration, real-time streaming,
a built `.pbix` file, multi-tenant support.

## 5. Stakeholders
| Stakeholder | Interest | Primary role in the system |
|---|---|---|
| Chief Executive / Regional managers | Headline performance, risks, actions | **Manager** – Executive Overview, Recommendations |
| Business / data analysts | Deep-dive analysis, forecasts, ad-hoc reports | **Business Analyst** – all analytics, reports, data-quality views |
| Data / IT administrator | Data loading, data quality, user access | **Administrator** – everything incl. uploads, ETL, users |
| Inventory & procurement team | Replenishment, supplier reliability | Consumers of inventory pages and replenishment recommendations (via analysts/managers) |
| Finance | Expenses, margins, operating profit | Consumers of expense analytics and exports |
| Marketing / CRM | Customer segments, retention, win-back | Consumers of customer analytics and segment exports |

## 6. Business requirements
| ID | Requirement | Priority |
|---|---|---|
| BR-01 | Consolidate sales, customer, product, inventory, supplier and expense data in one database | Must |
| BR-02 | Accept CSV and Excel files and process them automatically | Must |
| BR-03 | Detect and handle duplicates, missing values, inconsistent formats and invalid records; never silently drop data | Must |
| BR-04 | Prevent the same data from being loaded twice; support adding new data incrementally | Must |
| BR-05 | Record data-quality metrics and ETL history, and explain failures clearly | Must |
| BR-06 | Show executive KPIs (revenue, profit, margin, growth, customers, transactions) with alerts | Must |
| BR-07 | Analyse sales by region, business unit, category, product, channel and time, with drill-down | Must |
| BR-08 | Analyse customers: segments, lifetime value, retention, repeat purchases, behaviour | Must |
| BR-09 | Monitor stock levels, turnover, low/over-stock, stock-out risk, suppliers and operating expenses | Must |
| BR-10 | Forecast future sales and product demand with transparent accuracy | Must |
| BR-11 | Detect unusual sales, expense and inventory patterns and explain their business impact | Must |
| BR-12 | Generate actionable recommendations with evidence, priority and a suggested action | Must |
| BR-13 | Build custom reports with business filters and export to CSV and Excel | Must |
| BR-14 | Apply consistent filters (date, business unit, region, category, channel) across dashboards | Must |
| BR-15 | Restrict data access by role (Administrator, Business Analyst, Manager) | Must |
| BR-16 | Make the data available to Power BI | Should |
| BR-17 | Measure the platform's impact with reproducible numbers | Should |
| BR-18 | Run locally with one command, free and open-source software only | Must |

## 7. Assumptions & constraints
* Data is synthetic (reproducible with a fixed seed); prices in INR.
* Slash dates in source files are day-first (DD/MM/YYYY), the Indian/UK convention.
* Inventory is tracked at a single central distribution centre.
* The "current date" for stock and recency is the latest date present in the sales data.
* No paid services or cloud subscriptions may be required.
