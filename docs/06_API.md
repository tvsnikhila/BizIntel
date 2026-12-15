# 06 · REST API

Base URL: `http://localhost:8000/api/v1` · Interactive docs: **`/docs`** (Swagger UI) and `/redoc` ·
Schema: `docs/postman/openapi.json` · Postman: `docs/postman/BizIntel.postman_collection.json`
(generated from the schema by `scripts/export_postman.py`; run *Login* first – it stores the token).

## Authentication
```bash
curl -X POST localhost:8000/api/v1/auth/login -d "username=admin@bizintel.local&password=$SEED_ADMIN_PASSWORD"
# -> {"access_token": "...", "token_type": "bearer", "expires_in_minutes": 120, "user": {...}}
curl -H "Authorization: Bearer <token>" "localhost:8000/api/v1/executive/kpis?start_date=2025-01-01&end_date=2025-12-31"
```

## Common query parameters (global filters)
`start_date`, `end_date` (ISO dates), repeatable `region` (e.g. `NORTH`), `business_unit` (`ELEC`),
`category` (`Electronics`), `channel` (`ONLINE`). Paginated endpoints take `page` (≥1) and `page_size`
(1–500) and return `{items, total, page, page_size, pages}`.

## Endpoints
| Method & path | Roles | Purpose |
|---|---|---|
| `GET /health` | public | liveness + DB check |
| `POST /auth/login`, `GET /auth/me` | – / any | JWT login, current user |
| `GET/POST /users`, `PATCH /users/{id}` | admin | user management |
| `GET /filters/options` | any | filter values and data date range |
| `GET /executive/kpis · /trend · /business-units · /regions · /alerts` | any | executive overview |
| `GET /sales/trend · /breakdown?dimension= · /growth/monthly · /growth/yearly · /products · /products/underperforming` | admin, analyst | sales analytics |
| `GET /customers/summary · /retention · /cohorts · /segments · /clusters · /rfm-grid · /top · /behavior` | admin, analyst | customer analytics |
| `GET /inventory/summary · /stock · /turnover · /movements · /suppliers · /expenses/monthly · /expenses/by-region` | admin, analyst | inventory & operations |
| `GET /forecast · /forecast/scopes · /forecast/evaluations · /forecast/accuracy` | admin, analyst | forecasts & model metrics |
| `GET /anomalies · /anomalies/summary` | admin, analyst | anomaly detection results |
| `GET /recommendations`, `PATCH /recommendations/{id}` | any | recommendations & workflow status |
| `POST /analytics/refresh` · `GET /analytics/runs` | admin · admin, analyst | recompute analytics |
| `POST /uploads` · `GET /uploads` · `GET /uploads/dataset-types` | admin · admin, analyst | file uploads |
| `POST /etl/run` · `GET /etl/runs` · `/etl/runs/{id}` · `/etl/runs/{id}/status` · `/etl/rejected` · `/etl/quality` | admin · admin, analyst | ETL execution & history |
| `GET /reports/types` · `POST /reports/preview` · `GET /reports/export?format=csv|xlsx` | admin, analyst | reports & exports |

## Status codes and errors
| Code | When |
|---|---|
| 200 / 201 / 202 | OK / created (user, upload) / accepted (ETL started in background) |
| 401 | missing, invalid or expired token; wrong credentials |
| 403 | role not allowed |
| 404 | unknown run, recommendation, forecast scope |
| 409 | duplicate file, duplicate email, ETL already running, self-demotion |
| 422 | validation errors (bad dates, unknown enum value, page size, file type, empty file, bad report config) |
| 500 | unexpected error (logged with stack trace; generic message returned) |

Application errors use one shape: `{"error": {"code": "conflict", "message": "...", "details": {...}}}`.
FastAPI validation errors use its standard `{"detail": [...]}` shape.

## Logging & timing
Every response carries `X-Response-Time-ms` and `X-Request-ID`. Logs are JSON lines, e.g.
`{"ts": "...", "level": "INFO", "logger": "bizintel.api", "msg": "request", "method": "GET", "path": "/api/v1/sales/trend", "status": 200, "ms": 54.2}`.
