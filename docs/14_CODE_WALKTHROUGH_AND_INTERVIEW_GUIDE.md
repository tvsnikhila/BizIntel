# 14 · Code walkthrough & interview guide

## Part A – What each major file does

### Backend (`backend/app`)
| File | What it does | Talking point |
|---|---|---|
| `main.py` | Creates the FastAPI app, CORS, request-timing middleware, error handlers, routers, optional ETL scheduler | "Entry point; cross-cutting concerns live here, business logic does not." |
| `config.py` | Reads all settings from environment variables with Pydantic | "No secret is in code; the same image runs anywhere with a different `.env`." |
| `database.py` | SQLAlchemy engine, session factory, `get_db` dependency | connection pooling, `pool_pre_ping` |
| `core/security.py` | bcrypt hashing, JWT create/verify | why bcrypt is slow on purpose; what's in the token |
| `core/deps.py` | `get_current_user`, `require_roles(...)`, `get_filters`, `get_page` | dependency injection = reusable auth & validation |
| `core/exceptions.py` | domain errors → HTTP status + consistent JSON | services don't know about HTTP |
| `models/warehouse.py` | star schema (dimensions, facts, constraints, indexes) | grain, surrogate vs natural keys |
| `models/operations.py` | users, uploaded files, ETL runs, per-file quality, rejected rows, logs | auditability |
| `models/analytics.py` | stored outputs: segments, forecasts, evaluations, anomalies, recommendations, report runs | why results are persisted |
| `sql/reporting_views.sql` | the semantic layer (10 views) | CTEs, `LAG`, `RANK`, running totals |
| `etl/extract.py` | reads CSV/XLSX as text | why read as strings |
| `etl/cleaning.py` | pure helpers: dates, money, discounts, text | unit-testable, no DB |
| `etl/datasets.py` | one class per dataset: required columns, cleaning, imputation, validation rules | template-method pattern; one reason per rejected row |
| `etl/lookups.py` | code → surrogate-key maps (+ text aliases like "Web" → ONLINE) | |
| `etl/load.py` | upsert dimensions, insert-only facts, date dimension | idempotency |
| `etl/pipeline.py` | registration (SHA-256), run orchestration, savepoints, advisory lock, logging | failure isolation |
| `repositories/*.py` | parameterised SQL for sales, customers, inventory | SQL-injection safety with whitelists |
| `services/kpi_calculations.py` | the KPI formulas | single source of truth |
| `services/kpi_service.py` | executive KPIs, previous-period logic, alerts, filter options | |
| `services/etl_service.py` | upload handling, background runs, history, quality summary | |
| `services/analytics_job.py` | runs segmentation, forecasting, anomalies, recommendations; stores results | batch analytics after ETL |
| `services/recommendation_service.py` | 10 transparent rules with thresholds in `RULES_CONFIG` | explainability over black boxes |
| `services/report_service.py` | report builder, CSV/XLSX writers, timing | |
| `ml/forecasting.py` | 3 models, metrics, chronological evaluation | baseline, leakage, metric choice |
| `ml/segmentation.py` | RFM, K-Means with silhouette, churn & CLV | |
| `ml/anomalies.py` | robust z-scores, Isolation Forest, price-deviation rule | right tool per pattern |
| `routes/*.py` | thin HTTP layer per area | layered architecture |

### Scripts (`backend/scripts`)
`generate_data.py` (synthetic data + planted stories + mess), `seed.py` (users → data → ETL → analytics,
idempotent), `run_etl.py` (CLI), `measure_impact.py` (all reported numbers), `export_postman.py`,
`take_screenshots.py`, `reset_db.sh`.

### Frontend (`frontend/src`)
| File | Purpose |
|---|---|
| `api/client.js` | one place for fetch, JWT header, error parsing, query strings, downloads |
| `context/AuthContext.jsx` | logged-in user, login/logout, `can(page)` per role |
| `context/FilterContext.jsx` | global filters; `drill(key, value)` for click-to-filter |
| `hooks/useApi.js` | fetch-on-change with loading/error state and stale-response protection |
| `components/Layout.jsx` | collapsible sidebar (role-aware), header, sticky filter bar |
| `components/FilterBar.jsx`, `MultiSelect.jsx` | date range + presets, multi-select dimension filters |
| `components/DataTable.jsx`, `ui.jsx`, `ChartTooltip.jsx` | reusable table with pagination, cards, KPI tiles, badges, empty/error/loading states |
| `pages/*.jsx` | Executive, Sales, Customers, Inventory, Forecasting, Recommendations, Data Management, Reports, Users, Login |
| `utils/format.js`, `utils/colors.js` | Indian number formatting (lakh/crore); fixed colour per entity so filters never repaint series |

## Part B – How the components communicate (60-second version)
"Source files are uploaded through the React app to FastAPI, which fingerprints them and drops them in a
landing area. The ETL reads them as text, cleans and validates each row, writes bad rows to a review
table and loads good rows into a PostgreSQL star schema – dimensions first, then facts – skipping anything
already loaded. After a successful load an analytics job segments customers, forecasts sales, detects
anomalies and generates recommendations, storing everything in tables. The React dashboard calls REST
endpoints with a JWT; each route checks the role, validates the filters and runs parameterised SQL against
reporting views, so the browser, exports and Power BI all see the same numbers."

## Part C – Likely interview questions (with short answers)
**Why a star schema instead of normalised tables?** Analytical queries aggregate facts by many
dimensions; a star keeps joins simple and fast, matches how business users think (measures by
dimensions) and is what BI tools like Power BI expect.

**How do you prevent duplicate ingestion?** Two levels: SHA-256 of the file content (exact re-upload →
409) and unique natural keys on facts (overlapping rows are skipped and counted).

**What happens if a file is bad?** Missing columns → the file fails with a message listing missing and
found columns; row-level problems → those rows are rejected with a reason and stored; each file is in its
own savepoint so other files still load; the run is marked PARTIAL.

**Why not drop rows with missing values?** Only when the business meaning is unknown. Where a safe rule
exists (no discount recorded → 0; missing region → customer's home region) we impute and count it.

**How did you evaluate the forecast without leakage?** Chronological split, models fitted only on
training weeks, alpha tuned with time-series CV inside training, multi-step forecast of the hold-out,
compared with a seasonal-naive baseline using MAE/RMSE (MAPE only when defined). A unit test proves
future values cannot influence predictions. Caveat: model selection on the same hold-out is slightly optimistic.

**Why is MAPE sometimes not shown?** MAPE divides by the actual; near-zero actuals make it explode or
undefined, so the code returns `None` instead of a misleading number.

**Why robust z-scores (median/MAD)?** Mean and standard deviation are pulled by the outliers you are
trying to detect; median and MAD are not.

**Tell me about a mistake you fixed.** Isolation Forest alone missed clustered pricing errors (masking);
I added a per-product robust price rule and a test – choose the method for the pattern.

**How is access controlled?** JWT carries user id + role; every route has a `require_roles` dependency;
the user is re-loaded per request so disabled accounts stop working immediately; the UI hides pages but
the API is the real gate; Power BI uses a separate read-only DB role.

**How do you know the KPIs are right?** Formulas live in one module with unit tests; integration tests
recompute KPIs independently in pandas and compare; region totals reconcile to the company total.

**How would you scale this?** Materialised views refreshed after ETL, Redis caching, Celery workers for
ETL/analytics, read replicas for BI, partition `fact_sales` by month, containers on a managed platform.

**What business value does it show?** Measured in `IMPACT_REPORT.md`: ~85k messy rows cleaned and loaded
in about 20–25 s with full quality reporting, report generation several times faster than re-processing raw files
(excluding manual effort), and the engine surfaces concrete actions – a declining region, lapsing
high-value customers, stock-outs, unreliable suppliers, cost spikes – each with evidence.

## Part D – Demo script (5 minutes)
1. Log in as **manager** → Executive Overview: KPIs, alerts; click East in *Regional performance* → whole page filters.
2. Recommendations: open the East decline card → evidence and action; set status to *Acknowledged*.
3. Log out, log in as **analyst** → Sales: switch to weekly trend; click a category → drill into subcategories.
4. Forecasting: total revenue chart (actual vs model vs baseline, interval); accuracy table; anomalies list (pricing error).
5. Log in as **admin** → Data Management: upload `data/sample_uploads/new_sales_batch_2026_01.csv`, run ETL →
   1,500 loaded / 50 skipped; upload it again → 409; upload `broken_sales_missing_columns.csv` → clear failure message.
6. Reports: Sales summary by Month × Region → Export Excel.
7. Show `/docs` (Swagger) and `docs/IMPACT_REPORT.md`.
