# 02 · Functional (FRD) & non-functional requirements, user stories

## 1. Functional requirements
| ID | Function | Implemented in |
|---|---|---|
| FR-01 | Generate a reproducible synthetic dataset (~50k sales, 2 years, 9 datasets) with seasonality, anomalies and quality problems | `backend/scripts/generate_data.py` |
| FR-02 | Upload CSV/XLSX files (≤ 50 MB) to a landing area; detect dataset type from name or explicit choice | `POST /uploads`, `app/services/etl_service.py` |
| FR-03 | Reject files whose SHA-256 content was already uploaded (HTTP 409) | `app/etl/pipeline.py::register_file` |
| FR-04 | Validate required columns; fail the file with a message listing missing/found columns | `app/etl/datasets.py::DatasetProcessor.process` |
| FR-05 | Normalise headers, trim text, convert null tokens, parse multi-format dates, currency strings and percentages, standardise categorical values | `app/etl/cleaning.py`, dataset classes |
| FR-06 | Remove exact duplicate rows and repeated business keys (keep first) | `DatasetProcessor.process` |
| FR-07 | Impute where business rules allow (missing discount → 0, missing region → customer's region, missing unit cost → product cost, missing subcategory → "Unspecified") | dataset classes |
| FR-08 | Reject invalid business records with one reason each and store the raw row | `etl_rejected_record`, `GET /etl/rejected` |
| FR-09 | Load dimensions with upsert (SCD type 1) and facts insert-only, skipping existing keys (incremental, idempotent) | `app/etl/load.py` |
| FR-10 | Record each run, per-file quality report (completeness/validity before & after, duplicates, rejections, imputations, fixes) and a step log | `etl_run`, `etl_file_result`, `etl_log` |
| FR-11 | Run ETL manually (API/UI/CLI) or on a schedule (APScheduler, `ETL_SCHEDULE_MINUTES`) | `POST /etl/run`, `app/main.py`, `scripts/run_etl.py` |
| FR-12 | Only one ETL run at a time (PostgreSQL advisory lock) | `execute_run` |
| FR-13 | Executive KPIs with growth vs the previous equal-length (or calendar) period | `GET /executive/kpis` |
| FR-14 | Trend, breakdowns by any dimension, MoM/YoY growth, yearly summary, best/underperforming products | `/sales/*` |
| FR-15 | Customer summary, RFM segments, K-Means clusters, RFM grid, retention, cohorts, behaviour, top customers with CLV | `/customers/*` |
| FR-16 | Stock levels with status/risk/suggested order, turnover, movements, suppliers, expenses | `/inventory/*` |
| FR-17 | Weekly forecasts (revenue: total/region/BU; demand: category) with 3 models, chronological hold-out, MAE/RMSE/MAPE | `app/ml/forecasting.py`, `/forecast*` |
| FR-18 | Anomaly detection (robust z-score, Isolation Forest) with severity and business-impact text | `app/ml/anomalies.py`, `/anomalies` |
| FR-19 | Rule-based recommendations with evidence, priority, suggested action and workflow status | `app/services/recommendation_service.py`, `/recommendations` |
| FR-20 | Report builder (5 report types, group-by), preview and CSV/XLSX export; report runs are timed and logged | `/reports/*` |
| FR-21 | Global filters (date, region, business unit, category, channel) applied to every relevant query; drill-down by clicking charts | `FilterContext.jsx`, `get_filters` |
| FR-22 | JWT login; roles admin/analyst/manager; admin user management | `/auth/*`, `/users/*` |
| FR-23 | Swagger/OpenAPI docs and a Postman collection | `/docs`, `docs/postman/` |
| FR-24 | Reporting views + DAX for Power BI | `app/sql/reporting_views.sql`, `powerbi/` |

## 2. Non-functional requirements
| ID | Category | Requirement | How it is met / verified |
|---|---|---|---|
| NFR-01 | Performance | Dashboard API calls p95 < 500 ms on the demo dataset | Measured in `IMPACT_REPORT.md` (all measured p95 values are below 300 ms on a 2-core machine) |
| NFR-02 | Performance | Full ETL of ~85k source rows in < 2 minutes | Measured: 20–25 s across runs |
| NFR-03 | Security | Passwords hashed (bcrypt); JWT expiry; no secrets in code; parameterised SQL; least-privilege BI login | `core/security.py`, `.env.example`, `repositories/base.py`, `db/init` |
| NFR-04 | Security | Authorisation enforced on the server for every route | `require_roles` dependency; RBAC tests |
| NFR-05 | Reliability | A failing file never corrupts the warehouse or blocks other files | per-file SAVEPOINT; test `test_failed_file_does_not_block_other_files` |
| NFR-06 | Reliability | Re-running ETL never duplicates data | natural-key uniqueness + skip-existing; tests |
| NFR-07 | Maintainability | Layered architecture (routes → services → repositories → models), typed schemas, linted code | `ruff` in CI |
| NFR-08 | Testability | Automated tests ≥ 85 % line coverage, run in CI | 158 tests, 95 % coverage |
| NFR-09 | Observability | Structured JSON logs, request timing header, ETL logs in DB | `core/logging_config.py`, `X-Response-Time-ms` |
| NFR-10 | Portability | One-command start with Docker Compose; free/open-source only | `docker-compose.yml` |
| NFR-11 | Usability | Responsive layout, consistent filters, loading/empty/error states, keyboard-reachable controls | React components |
| NFR-12 | Accuracy & honesty | No fabricated metrics; ML evaluated without leakage; synthetic data clearly labelled | `ML_EVALUATION.md`, UI badge |

## 3. User stories & acceptance criteria
| ID | As a… | I want… | So that… | Acceptance criteria |
|---|---|---|---|---|
| US-01 | Manager | to see revenue, profit, margin, growth, customers and transactions for a period | I know how the business is doing | Given a date range, KPI cards show values and growth vs the previous period; values reconcile with the warehouse (`test_kpis_match_independent_calculation`) |
| US-02 | Manager | key alerts on the overview | I focus on what needs attention | Alerts list shows high-priority recommendations, stock-out risk and anomaly counts, each linking to the detail page |
| US-03 | Manager | prioritised recommendations with evidence | I can decide and delegate | Each card has priority, evidence numbers, suggested action; I can set status (acknowledged / in progress / done / dismissed) |
| US-04 | Analyst | to filter every chart by date, region, BU, category and channel | analyses are consistent | Changing a filter refreshes all dependent charts; clicking a bar drills into that member |
| US-05 | Analyst | best and underperforming products | I can act on the assortment | Products are ranked by revenue/profit/units/margin; underperformers show last-90 vs prior-90-day change |
| US-06 | Analyst | customer segments, CLV and retention | marketing can target customers | RFM segments, K-Means clusters, cohort table and top customers with CLV are shown |
| US-07 | Analyst | sales and demand forecasts with accuracy | I can trust or challenge them | Forecast chart shows actual, model, baseline, interval; MAE/RMSE/MAPE vs seasonal-naive baseline are shown |
| US-08 | Analyst | to export a filtered report to Excel | I can share it | Report preview works; CSV and XLSX downloads contain the filtered rows and an "About" sheet |
| US-09 | Administrator | to upload a CSV/Excel file and run ETL | new data appears in dashboards | Upload returns 201; duplicate file returns 409; run shows status, rows loaded/skipped/rejected; analytics refresh automatically |
| US-10 | Administrator | to review data quality and rejected rows | I can fix source problems | Quality page shows validity before/after per dataset and rejected rows with reason and raw values |
| US-11 | Administrator | clear errors when a file is wrong | I can correct it quickly | A file with missing columns fails with a message listing missing and found columns; other files still load |
| US-12 | Administrator | to manage users and roles | access stays appropriate | I can create users, change roles, disable accounts; I cannot demote or disable myself |
| US-13 | Inventory planner (via analyst) | to see items at stock-out risk with suggested order quantities | I can replenish in time | Stock table filters by status/risk; replenishment recommendations show cover vs lead time and order quantity |
| US-14 | Finance (via analyst) | to spot unusual expenses | overspend is caught | Expense anomalies are listed with expected vs actual and explanation; recommendations group them by region/category |
| US-15 | BI developer | to connect Power BI to the warehouse | I can build corporate reports | Read-only login, documented views, relationships and DAX measures |
