# 03 · System architecture

## 1. Architecture diagram
```mermaid
flowchart LR
    subgraph Sources["Source files (synthetic)"]
        CSV["CSV / Excel<br/>sales, customers, products,<br/>inventory, expenses, suppliers..."]
    end
    subgraph Browser["Browser"]
        UI["React + Tailwind + Recharts<br/>(Vite build served by nginx)"]
    end
    subgraph API["FastAPI backend (Python)"]
        R["Routes<br/>(HTTP, validation, RBAC)"] --> S["Services<br/>(business logic)"]
        S --> Repo["Repositories<br/>(parameterised SQL)"]
        S --> ETL["ETL pipeline<br/>extract → transform/validate → load"]
        S --> ML["Analytics job<br/>forecasting · RFM/K-Means · anomalies · recommendations"]
        SCH["APScheduler<br/>(optional scheduled ETL)"] --> ETL
    end
    subgraph DB["PostgreSQL 16"]
        W[("Star schema<br/>3 facts + 7 dimensions")]
        V[("Reporting views<br/>vw_*")]
        O[("Ops & results<br/>etl_*, users, forecasts,<br/>anomalies, recommendations")]
    end
    PBI["Power BI Desktop<br/>(read-only login)"]

    CSV -- "upload (multipart)" --> R
    UI -- "JSON over /api/v1 + JWT" --> R
    ETL --> W
    Repo --> V
    V --> W
    ML --> O
    Repo --> O
    PBI --> V
```

## 2. How the pieces communicate
1. **Browser → API.** The React app calls `/api/v1/...` with a `Authorization: Bearer <JWT>` header
   (`frontend/src/api/client.js`). In development Vite proxies `/api` to `localhost:8000`; in Docker,
   nginx proxies `/api` to the `backend` container, so the browser only ever talks to one origin.
2. **Route → Service → Repository.** A route (`app/routes/*.py`) parses query parameters into typed
   Pydantic objects (e.g. `FilterParams`), checks the user's role with `require_roles(...)`, and calls a
   service or repository. Repositories build SQL with *bound parameters* only and query the reporting
   views. Results are validated against response schemas and returned as JSON.
3. **Uploads → ETL.** `POST /uploads` streams the file to disk, hashes it, stores it in the landing
   area and registers it as `PENDING`. `POST /etl/run` creates an `etl_run` row and processes pending
   files in a background task (dimensions first, then facts). On success the analytics job recomputes
   segments, forecasts, anomalies and recommendations, which are stored in tables.
4. **Analytics → API.** Forecast/anomaly/recommendation endpoints read the stored results, so they are
   fast and auditable (`analytics_run_id` on every row).
5. **Power BI → PostgreSQL.** Power BI connects directly to PostgreSQL with a read-only role and reads
   the same views the API uses.

## 3. Request lifecycle example – `GET /api/v1/executive/kpis?start_date=2025-01-01&end_date=2025-12-31&region=EAST`
```mermaid
sequenceDiagram
    participant B as Browser
    participant M as Middleware
    participant R as executive.kpis route
    participant D as Dependencies
    participant S as kpi_service
    participant P as PostgreSQL
    B->>M: GET + Bearer token
    M->>R: (timer starts, request id)
    R->>D: get_current_user (decode JWT, load user) + require_roles
    R->>D: get_filters (validate dates, normalise codes)
    R->>S: kpi_summary(filters)
    S->>P: totals for period (vw_sales_enriched)
    S->>P: totals for previous period
    S-->>R: dict with growth, margin (kpi_calculations)
    R-->>M: KpiSummary JSON (validated)
    M-->>B: 200 + X-Response-Time-ms
```

## 4. Technology choices
| Technology | Why it was chosen |
|---|---|
| **PostgreSQL** | Mature open-source RDBMS with window functions, CTEs, views, JSONB, `ON CONFLICT` upserts and advisory locks – all used here |
| **SQLAlchemy 2 + Alembic** | ORM models document the schema; Alembic gives versioned, repeatable migrations |
| **FastAPI** | Type hints → automatic validation and Swagger docs; dependency injection makes auth/filters reusable; fast |
| **Pydantic** | One definition of request/response shapes and settings (from environment variables) |
| **Pandas / NumPy** | Vectorised cleaning and transformation in the ETL; data generation |
| **scikit-learn** | Ridge regression, K-Means, silhouette score, Isolation Forest, TimeSeriesSplit – standard and explainable |
| **JWT (PyJWT) + bcrypt** | Stateless auth that suits a SPA + API; bcrypt is a deliberately slow password hash |
| **React + Vite + Tailwind** | Component model for a multi-page dashboard; fast dev server; utility CSS keeps styling consistent |
| **Recharts** | Declarative React charts with tooltips and click events (used for drill-down) |
| **APScheduler** | Lightweight in-process scheduler for periodic ETL without extra infrastructure |
| **Pytest + pytest-cov** | Fixtures make it easy to build a real test database once per session |
| **Docker Compose** | One command starts the database, API and web app identically on any machine |
| **GitHub Actions** | Free CI: lint, tests with a PostgreSQL service, frontend build, image build |

## 5. Folder structure
```
bizintel/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app: middleware, routers, scheduler
│   │   ├── config.py            # settings from environment variables
│   │   ├── database.py          # engine, session, Base
│   │   ├── core/                # security (JWT, bcrypt), deps (auth, filters), exceptions, logging
│   │   ├── models/              # SQLAlchemy models: warehouse.py (star schema), operations.py, analytics.py
│   │   ├── schemas/             # Pydantic request/response models
│   │   ├── routes/              # HTTP layer, one module per area
│   │   ├── services/            # business logic: KPIs, ETL use-cases, analytics job, recommendations, reports
│   │   ├── repositories/        # SQL queries (sales, customers, inventory)
│   │   ├── etl/                 # extract, cleaning, datasets (validation rules), lookups, load, pipeline
│   │   ├── ml/                  # forecasting, segmentation, anomalies (pure functions/classes)
│   │   └── sql/reporting_views.sql
│   ├── alembic/versions/        # 0001 schema, 0002 reporting views
│   ├── scripts/                 # generate_data, seed, run_etl, measure_impact, export_postman, take_screenshots
│   └── tests/                   # 158 pytest tests
├── frontend/src/
│   ├── api/client.js            # fetch wrapper (JWT, errors, downloads)
│   ├── context/                 # AuthContext (user/roles), FilterContext (global filters)
│   ├── components/              # Layout, FilterBar, DataTable, charts helpers, UI primitives
│   └── pages/                   # one file per dashboard page
├── powerbi/                     # connection guide, DAX measures, analytical SQL
├── db/init/                     # read-only reporting role
├── data/raw | landing | sample_uploads
├── docs/                        # this documentation
├── docker-compose.yml, .env.example, .github/workflows/ci.yml
└── README.md, PROJECT_STATUS.md
```

## 6. ETL workflow diagram
See [`05_ETL.md`](05_ETL.md#1-workflow).

## 7. Security design
* Passwords: bcrypt hashes, never returned by the API. Login errors do not reveal whether the email exists.
* Tokens: HS256 JWT with `sub` (user id), `role`, `exp`; secret from `JWT_SECRET_KEY`. Disabled users are
  rejected even with a valid token because the user is re-loaded on each request.
* Authorisation: enforced server-side on every route (`require_roles`); the UI only hides what the API forbids anyway.
* Input validation: Pydantic types, enums (`Literal`), ranges (`page_size ≤ 500`), file type/size limits.
* SQL injection: all user values are bound parameters; dynamic identifiers come from whitelists only.
* Secrets: only in `.env` (git-ignored). `.env.example` contains placeholders and *local-demo* passwords.
* BI access: a separate read-only PostgreSQL role.
* Production hardening not done here (documented in `13_LIMITATIONS_AND_FUTURE.md`): HTTPS, refresh tokens,
  rate limiting, audit logs, secret manager.
