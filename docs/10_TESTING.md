# 10 · Testing & quality

## Strategy
| Layer | What is tested | Where |
|---|---|---|
| Unit | cleaning helpers (dates, money, discounts, headers, null tokens), KPI formulas, ML metrics/models/segmentation/anomaly methods | `test_cleaning.py`, `test_kpi_calculations.py`, `test_ml.py` |
| ETL integration | full pipeline on a generated dataset: every dataset loads, injected problems are removed/rejected, measures computed correctly, row accounting, duplicate-file block, **incremental load**, failure with clear message, partial failure isolation, unsupported files | `test_etl.py` |
| Database | tables, FKs, unique/check/FK constraints enforced, every reporting view queries, migration head, window-function correctness | `test_database.py` |
| Authentication & RBAC | bcrypt, JWT round-trip, login success/failure (no user enumeration), missing/invalid/expired tokens, role matrix for 7 route groups, admin-only actions, user CRUD, self-demotion guard | `test_auth.py` |
| API integration | every GET endpoint, filters (single & multi-value), drill-down, shares sum to 100 %, invalid inputs → 422, pagination correctness, empty results, 404s, forecast payload, recommendation workflow, report preview/CSV/XLSX, upload validation (type, empty, duplicate) + ETL via API | `test_api.py` |
| Business metrics | API KPIs reconciled with **independent** pandas calculations; regions reconcile to company total; repeat-purchase rate; MoM/YoY; stock = Σ movements; turnover formula; planted business stories are detected; forecast evaluation is chronological | `test_business_metrics.py` |

## How the test database works
`tests/conftest.py` points the app at `TEST_DATABASE_URL`, rebuilds the schema **with the real Alembic
migrations**, generates a smaller synthetic dataset (20k transactions, seed 7), runs the **real ETL and
analytics job once per session**, and creates one user per role. Tests then exercise the real stack
(PostgreSQL features such as views, window functions and advisory locks cannot be faked with SQLite).

## Results (measured)
* **158 tests, all passing** (`pytest -q`, ~30 s on a 2-core machine).
* Line coverage of `backend/app`: **94.5 %** (pytest-cov; see `docs/metrics/coverage.json`).

| File | Tests |
|---|---:|
| test_api.py | 57 |
| test_cleaning.py | 24 |
| test_auth.py | 17 |
| test_database.py | 17 |
| test_etl.py | 13 |
| test_ml.py | 14 |
| test_kpi_calculations.py | 9 |
| test_business_metrics.py | 8 |

## Running
```bash
cd backend
pip install -r requirements-dev.txt
export TEST_DATABASE_URL=postgresql+psycopg2://bizintel:<pw>@localhost:5432/bizintel_test   # an EMPTY database; it is wiped
pytest --cov=app --cov-report=term-missing
ruff check app tests scripts alembic/env.py
```
With Docker: `docker compose exec db createdb -U bizintel bizintel_test` then run pytest against `localhost:5432`.

## Continuous integration
`.github/workflows/ci.yml` runs on every push/PR: ruff lint → pytest with a PostgreSQL 16 service and a
**coverage gate of 85 %** → frontend `npm ci && npm run build` → `docker compose build`.

## Manual / exploratory checks performed
* Every page opened as admin and as manager (screenshots in `/screenshots`), filters and drill-down clicked.
* Analytical SQL in `powerbi/reporting_queries.sql` executed against the seeded database without errors.
* The read-only reporting role can `SELECT` views and is denied `DELETE`.

## Logging & error handling
* Structured JSON logs (`app/core/logging_config.py`) for requests, ETL steps and analytics runs.
* Domain exceptions → consistent JSON errors (`app/core/exceptions.py`); unexpected errors are logged with stack traces and return a generic 500.
