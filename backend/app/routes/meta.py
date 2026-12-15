"""Health check and filter options."""
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.deps import ALL_ROLES, require_roles
from app.database import get_db
from app.schemas.analytics import FilterOptions
from app.services import kpi_service

router = APIRouter(tags=["Meta"])


@router.get("/health", summary="Liveness + database connectivity check")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "ok"}


@router.get("/filters/options", response_model=FilterOptions, summary="Values for the dashboard filter bar")
def filter_options(db: Session = Depends(get_db), _=Depends(require_roles(*ALL_ROLES))):
    return kpi_service.filter_options(db)
