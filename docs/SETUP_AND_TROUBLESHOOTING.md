# Setup & troubleshooting

## Option A – Docker (recommended, one command)
Prerequisites: Docker Desktop (or Docker Engine + Compose v2).
```bash
git clone <your-repo-url> bizintel && cd bizintel
cp .env.example .env          # then edit: set POSTGRES_PASSWORD, JWT_SECRET_KEY, demo passwords
docker compose up --build
```
First start takes a few minutes: images build, the database is created, the backend runs migrations,
generates the synthetic data, runs the ETL and the analytics job (≈ 30–60 s), then starts the API.
* Dashboard: http://localhost:8080 (log in with the `SEED_*` credentials from `.env`)
* API docs: http://localhost:8000/docs
* PostgreSQL: `localhost:5432` (for Power BI / psql)

Stop: `docker compose down` · Reset everything (deletes data): `docker compose down -v`

## Option B – Local development without Docker
Prerequisites: Python 3.12+, Node 20+, PostgreSQL 16.
```bash
# 1. database
createuser -P bizintel            # choose a password
createdb -O bizintel bizintel
# 2. backend
cp .env.example .env              # set DATABASE_URL=postgresql+psycopg2://bizintel:<pw>@localhost:5432/bizintel and JWT_SECRET_KEY
cd backend
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
alembic upgrade head
python scripts/seed.py            # users + synthetic data + ETL + analytics
uvicorn app.main:app --reload     # http://localhost:8000/docs
# 3. frontend (new terminal)
cd frontend && npm install && npm run dev               # http://localhost:5173
```

## Useful commands
| Task | Command (from `backend/`) |
|---|---|
| Regenerate data | `python scripts/generate_data.py --seed 42 --transactions 50000` |
| Run ETL on a folder | `python scripts/run_etl.py --register-dir ../data/raw` |
| Recompute analytics | `python scripts/seed.py --force-analytics` or `POST /api/v1/analytics/refresh` |
| Reset the database (dev) | `./scripts/reset_db.sh` |
| Tests | `TEST_DATABASE_URL=... pytest --cov=app` |
| Measure impact | `MEASURE_DATABASE_URL=... python scripts/measure_impact.py` |
| Screenshots | `pip install playwright && playwright install chromium && python scripts/take_screenshots.py --base http://localhost:8080` |
| Postman collection | `python scripts/export_postman.py` |

## Troubleshooting
| Symptom | Cause / fix |
|---|---|
| `Field required: database_url` or `jwt_secret_key` on start | `.env` missing or not loaded – copy `.env.example` to `.env` in the repo root; `JWT_SECRET_KEY` must be ≥ 16 characters |
| `port is already allocated` (5432/8000/8080) | another service uses the port – change `POSTGRES_PORT`, `BACKEND_PORT` or `FRONTEND_PORT` in `.env` |
| Backend container restarts, logs show `password authentication failed` | the `pgdata` volume was created with an older password – `docker compose down -v` (deletes data) or use the old password |
| Login fails with demo users | `SEED_*_PASSWORD` were empty at first start, so users were skipped – set them and run `docker compose exec backend python scripts/seed.py` |
| Dashboard shows "No data" | seed did not finish – check `docker compose logs backend`; run the seed command above |
| Upload returns 409 | that exact file content was already uploaded (duplicate ingestion prevented) – this is expected |
| Upload returns 422 "Could not determine the dataset type" | choose the dataset type in the form, or name the file e.g. `sales_*.csv` |
| ETL file FAILED: "missing required column(s)" | rename/add columns as listed (see `GET /api/v1/uploads/dataset-types`) and re-upload |
| `409 ETL run … is still running` | wait; a run that crashed is marked FAILED automatically, the lock is released on connection close |
| Frontend 502 / network error in Docker | backend still starting (seed runs first) – wait for `starting API` in the backend logs |
| CORS error in local dev | use the Vite dev server (proxies `/api`) or add your origin to `CORS_ORIGINS` |
| Tests wipe my data | `TEST_DATABASE_URL` must point to a separate empty database (the schema is dropped) |
| Power BI cannot connect | see `powerbi/CONNECTING_POWER_BI.md` (read-only role, Npgsql, encryption prompt) |
| Charts look different from screenshots | screenshots use the default 2025 period; the data is regenerated only when `data/raw` is empty |
