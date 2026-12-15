# Project status

Legend: ✅ done and verified · ⚠️ done, not verifiable in the build environment · ⏳ future enhancement

## Phase 1 – Requirements, architecture, structure
- ✅ BRD, stakeholders, objectives (`docs/01`), FRD/NFR/user stories (`docs/02`)
- ✅ Architecture & technology rationale (`docs/03`), folder structure, `.env.example`, `.gitignore`

## Phase 2 – Synthetic data & database
- ✅ Reproducible generator: 51k raw sales rows (49.6k valid) over 2024–2025, 9 datasets, seasonality, planted stories, deliberate quality problems, CSV + Excel
- ✅ Star schema (3 facts, 7 dimensions), PKs/FKs/unique/check constraints, indexes
- ✅ Alembic migrations (`0001` schema, `0002` reporting views); ER diagram

## Phase 3 – ETL
- ✅ Extract CSV/XLSX · header normalisation · null tokens · multi-format dates · currency/percent parsing
- ✅ Exact & key de-duplication · imputation rules · business validation with one reason per rejected row
- ✅ Dimension upsert, insert-only facts, incremental loading, SHA-256 duplicate-file block
- ✅ Run history, per-file quality reports, step logs, rejected-row store, advisory lock
- ✅ Manual (UI/API/CLI) and scheduled (APScheduler) execution; per-file failure isolation

## Phase 4 – Backend API
- ✅ Layered FastAPI (53 paths): auth, users, executive, sales, customers, inventory, forecast, anomalies, recommendations, analytics, uploads, ETL, reports
- ✅ Filters, pagination, validation, consistent errors, JSON logging, timing headers, Swagger

## Phase 5 – Frontend
- ✅ React + Tailwind + Recharts; collapsible sidebar; 8 dashboard pages + users + login
- ✅ Global filters, drill-down by click, loading/empty/error states, role-aware navigation
- ✅ `npm run build` succeeds; pages reviewed via Playwright screenshots

## Phase 6 – Predictive analytics
- ✅ Forecasting: 3 models × 18 series, chronological hold-out, MAE/RMSE/MAPE, leakage test, intervals
- ✅ RFM + K-Means (silhouette-selected k), CLV estimate
- ✅ Anomaly detection: robust z-scores (daily sales, expenses, prices) + Isolation Forest (transactions, write-offs)

## Phase 7 – Recommendations & reporting
- ✅ 10 explainable rules with evidence, priority, action, workflow status
- ✅ Report builder (5 types), preview, CSV/XLSX export, report timing log

## Phase 8 – Auth, testing, Docker, CI
- ✅ JWT, bcrypt, 3 roles, server-side RBAC, admin user management
- ✅ 158 pytest tests passing, 94.5 % coverage; Ruff clean
- ✅ GitHub Actions workflow (lint, tests with PostgreSQL service + 85 % gate, frontend build, image build)
- ⚠️ Dockerfiles + Compose written and validated with `docker compose config`; images not built here (Docker Hub blocked). Entrypoint steps verified natively.
- ⚠️ CI workflow written; not executed on GitHub from this environment

## Phase 9 – Power BI, documentation, impact
- ✅ Reporting views, read-only role (verified: SELECT allowed, DELETE denied), DAX measures, connection guide, analytical SQL (executed)
- ⚠️ No `.pbix` built (Power BI Desktop not available)
- ✅ Full documentation set, traceability matrix, interview guide
- ✅ Measured impact report (`scripts/measure_impact.py`), screenshots, Postman collection generated from OpenAPI

## Next steps
- ⏳ Run `docker compose up --build` locally and push to GitHub to trigger CI
- ⏳ Build the Power BI report following `powerbi/CONNECTING_POWER_BI.md`
- ⏳ See `docs/13_LIMITATIONS_AND_FUTURE.md` for the roadmap
