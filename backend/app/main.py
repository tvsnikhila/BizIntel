"""FastAPI application entry point.

Run locally:  uvicorn app.main:app --reload   (from the backend/ folder)
Swagger UI:   http://localhost:8000/docs
"""
import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging_config import configure_logging
from app.routes import (
    analytics_admin,
    anomalies,
    auth,
    customers,
    etl,
    executive,
    forecasting,
    inventory,
    meta,
    recommendations,
    reports,
    sales,
    users,
)

settings = get_settings()
configure_logging(settings.log_level)
logger = logging.getLogger("bizintel.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler = None
    if settings.etl_schedule_minutes > 0:
        # Scheduled ETL: process any files waiting in the landing area every N minutes
        from apscheduler.schedulers.background import BackgroundScheduler

        from app.services.etl_service import run_pending_files

        scheduler = BackgroundScheduler(timezone="UTC")
        scheduler.add_job(run_pending_files, "interval", minutes=settings.etl_schedule_minutes,
                          id="scheduled_etl", max_instances=1, coalesce=True)
        scheduler.start()
        logger.info("etl_scheduler_started", extra={"every_minutes": settings.etl_schedule_minutes})
    yield
    if scheduler:
        scheduler.shutdown(wait=False)


app = FastAPI(
    title="BizIntel API",
    version="1.0.0",
    description=(
        "Enterprise Business Intelligence & Analytics Platform (portfolio project). "
        "All data is **synthetic**. Authenticate with `POST /api/v1/auth/login` "
        "(or the Authorize button) using the demo credentials from `.env`."
    ),
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition", "X-Response-Time-ms", "X-Request-ID"],
)


@app.middleware("http")
async def request_logging(request: Request, call_next):
    """Log every request with its duration and attach timing/request-id headers."""
    request_id = request.headers.get("X-Request-ID", uuid.uuid4().hex[:12])
    start = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
    response.headers["X-Response-Time-ms"] = str(elapsed_ms)
    response.headers["X-Request-ID"] = request_id
    logger.info("request", extra={"method": request.method, "path": request.url.path,
                                  "status": response.status_code, "ms": elapsed_ms, "request_id": request_id})
    return response


register_exception_handlers(app)

for module in (meta, auth, users, executive, sales, customers, inventory, forecasting, anomalies,
               recommendations, analytics_admin, etl, reports):
    app.include_router(module.router, prefix=settings.api_prefix)


@app.get("/", include_in_schema=False)
def root():
    return {"name": "BizIntel API", "docs": "/docs", "health": f"{settings.api_prefix}/health"}
