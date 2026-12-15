# BizIntel – Enterprise Business Intelligence & Analytics Platform

> End-to-end BI platform for a **fictional** multi-region retailer: automated ETL from messy CSV/Excel
> files → PostgreSQL star schema → FastAPI analytics API → React dashboards, with forecasting, customer
> segmentation, anomaly detection, explainable recommendations, report exports and a Power BI layer.
> **All data is synthetic.**

![CI](https://img.shields.io/badge/CI-GitHub_Actions-blue) ![Tests](https://img.shields.io/badge/tests-158_passing-brightgreen) ![Coverage](https://img.shields.io/badge/coverage-94.5%25-brightgreen) ![Python](https://img.shields.io/badge/python-3.12+-blue) ![License](https://img.shields.io/badge/data-synthetic-orange)

![Executive overview](screenshots/01_executive_overview.png)

## Why this project
Meridian Retail (fictional) keeps sales, customers, inventory and expenses in disconnected exports full of
duplicates and inconsistent formats, so reporting is slow and problems are found late. BizIntel turns those
files into one trusted warehouse and tells managers **what is happening, why, and what to do next**.

| Measured on the synthetic dataset ([full report](docs/IMPACT_REPORT.md)) | |
|---|---|
| Source rows processed per full load | **84,400** across 9 files (CSV + Excel) |
| Duplicates removed / invalid rows quarantined | **1,232 / 586** (every row accounted for) |
| Sales rows valid as received → after cleaning | **5.1 % → 98.8 %** |
| Full ETL on a fresh database | **≈ 21–25 s** (2-core machine) |
| Same monthly regional report: warehouse vs re-processing raw files | **2.7–5× faster** across runs (machine time only; manual effort excluded) |
| API p95 latency (16 dashboard endpoints, in-process) | **< 300 ms** each |
| Total-revenue forecast, 16-week hold-out | **MAPE 14.0 %** vs 18.9 % seasonal-naive baseline |
| Planted business events detected | flash-sale spike, marketing-cost spike, 3/3 stock write-offs, 14/14 loaded pricing errors |
| Automated tests | **158 passing, 94.5 % line coverage** |

## Features
* **Data management** – upload CSV/XLSX, SHA-256 duplicate-file protection, automated ETL (manual,
  CLI or scheduled), schema & business-rule validation, imputation, incremental loading, per-file quality
  report (completeness and validity before/after), rejected-row browser, run history with logs.
* **Star-schema warehouse** – 3 facts, 7 dimensions, constraints, indexes, Alembic migrations, 10 reporting
  views using CTEs and window functions.
* **Dashboards (React)** – Executive Overview, Sales, Customers, Inventory & Operations, Forecasting &
  Anomalies, Recommendations, Data Management, Reports, User Management; global filters (date, region,
  business unit, category, channel) and click-to-drill-down.
* **Analytics & ML** – weekly sales/demand forecasts (seasonal-naive baseline, growth-adjusted naive, Ridge
  with Fourier seasonality) evaluated on a chronological hold-out; RFM + K-Means segmentation and CLV;
  robust z-score and Isolation Forest anomaly detection with business-impact explanations.
* **Recommendations** – 10 transparent rules (declining regions, replenishment, low margin, expense spikes,
  operating efficiency, high-value & lapsing customers, overstock, supplier reliability, declining
  products, channel mix) each with evidence, priority, suggested action and workflow status.
* **Reports** – custom report builder, preview, CSV/Excel export (with an "About" sheet).
* **Security** – JWT auth, bcrypt, role-based access (Administrator, Business Analyst, Manager),
  parameterised SQL, env-based secrets, read-only DB role for BI.
* **Engineering** – layered FastAPI (routes → services → repositories → models), Pydantic schemas,
  Swagger, structured JSON logs, Pytest (unit, integration, DB, auth, KPI, ML), GitHub Actions, Docker Compose.
* **Power BI** – reporting views, connection guide, documented DAX measures (no `.pbix` included – see below).

## Architecture
![Architecture](docs/images/architecture.png)

Data flow: files → ETL (`backend/app/etl`) → star schema → reporting views → API (`backend/app/routes`)
→ React (`frontend/src`); after each load, `services/analytics_job.py` stores segments, forecasts,
anomalies and recommendations. Details: [Architecture](docs/03_ARCHITECTURE.md) ·
[ER diagram](docs/images/er_diagram.png) · [ETL workflow](docs/images/etl_workflow.png).

## Technology stack
| Layer | Tools |
|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic, PyJWT, bcrypt, APScheduler |
| Data & ML | PostgreSQL 16, Pandas, NumPy, scikit-learn |
| Frontend | React 18, Vite, Tailwind CSS, Recharts, React Router |
| Quality | Pytest, pytest-cov, Ruff, GitHub Actions |
| Delivery | Docker, Docker Compose, nginx |
| BI / API tools | Power BI (reporting layer), Swagger/OpenAPI, Postman collection |

## Quick start (one command)
```bash
cp .env.example .env      # edit the passwords and JWT_SECRET_KEY
docker compose up --build
```
* Dashboard → http://localhost:8080 · API docs → http://localhost:8000/docs
* Demo logins (local only, from `.env`): `admin@bizintel.local`, `analyst@bizintel.local`, `manager@bizintel.local`

First start generates the synthetic data and runs ETL + analytics automatically (~1 minute after the images
are built). Local setup without Docker, all commands and troubleshooting:
[docs/SETUP_AND_TROUBLESHOOTING.md](docs/SETUP_AND_TROUBLESHOOTING.md).

> Verification note: the Docker images and compose file are syntax-validated but could not be started in
> the environment this was built in (no Docker Hub access). The same start-up steps (migrate → seed →
> serve) were run natively against PostgreSQL 16 and the full test suite passes. Please run
> `docker compose up --build` once on your machine before demoing.

## Demo walkthrough
1. **Manager** → Executive Overview → click *East* in Regional performance (whole page filters) → Recommendations.
2. **Analyst** → Sales (weekly trend, drill into a category) → Customers (segments, cohorts) → Forecasting.
3. **Admin** → Data Management → upload `data/sample_uploads/new_sales_batch_2026_01.csv` → *Run ETL*
   (1,500 loaded, 50 skipped as already loaded) → upload it again (409 duplicate) → upload
   `broken_sales_missing_columns.csv` (clear failure message).
4. Reports → *Sales summary* by Month × Region → Export Excel.

## Screenshots
| | |
|---|---|
| ![Sales](screenshots/02_sales_analytics.png) Sales analytics | ![Customers](screenshots/03_customer_analytics.png) Customer analytics |
| ![Inventory](screenshots/04_inventory_operations.png) Inventory & operations | ![Forecasting](screenshots/05_forecasting_anomalies.png) Forecasting & anomalies |
| ![Recommendations](screenshots/06_recommendations.png) Recommendations | ![Data](screenshots/07_data_management.png) Data management |
| ![Reports](screenshots/08_reports.png) Reports | ![Manager](screenshots/09_manager_view.png) Manager's restricted view |

## Project structure
```
backend/   FastAPI app (app/), Alembic migrations, scripts (data generation, seed, ETL CLI, impact measurement), tests
frontend/  React + Tailwind + Recharts dashboard
powerbi/   Power BI connection guide, DAX measures, analytical SQL
db/init/   read-only reporting role for BI tools
data/      raw synthetic files, landing area, sample uploads
docs/      business & technical documentation, impact report, Postman collection
```

## Documentation
| Business | Technical | Delivery |
|---|---|---|
| [BRD: problem, objectives, stakeholders](docs/01_BUSINESS_REQUIREMENTS.md) | [Architecture & tech choices](docs/03_ARCHITECTURE.md) | [Testing](docs/10_TESTING.md) |
| [FRD, NFRs, user stories](docs/02_FUNCTIONAL_REQUIREMENTS.md) | [Database & ER diagram](docs/04_DATABASE.md) | [Agile plan](docs/11_AGILE_PLAN.md) |
| [KPI definitions](docs/07_KPI_DEFINITIONS.md) | [ETL pipeline](docs/05_ETL.md) | [Traceability matrix](docs/12_TRACEABILITY_MATRIX.md) |
| [Business insights](docs/09_BUSINESS_INSIGHTS.md) | [API](docs/06_API.md) · [Postman](docs/postman/) | [Limitations & roadmap](docs/13_LIMITATIONS_AND_FUTURE.md) |
| [Measured impact](docs/IMPACT_REPORT.md) | [ML evaluation](docs/08_ML_EVALUATION.md) | [Code walkthrough & interview guide](docs/14_CODE_WALKTHROUGH_AND_INTERVIEW_GUIDE.md) |
| [Power BI](powerbi/README.md) | [Setup & troubleshooting](docs/SETUP_AND_TROUBLESHOOTING.md) | [Project status](PROJECT_STATUS.md) |

## Honesty notes
* Data, company, customers and suppliers are fictional; insights describe the synthetic data only.
* Every metric in this README comes from `backend/scripts/measure_impact.py` or pytest output; re-run them to reproduce.
* No Power BI `.pbix` file is included; the reporting layer and DAX are provided but were not tested inside Power BI Desktop.
* Forecast models are selected on the hold-out they are scored on, so reported accuracy is slightly optimistic ([details](docs/08_ML_EVALUATION.md)).
