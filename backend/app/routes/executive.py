"""Executive overview (available to every role, including managers)."""
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import ALL_ROLES, get_filters, require_roles
from app.database import get_db
from app.repositories import sales_repository
from app.schemas.analytics import Alert, BreakdownRow, KpiSummary, TrendPoint
from app.schemas.common import FilterParams
from app.services import kpi_service

router = APIRouter(prefix="/executive", tags=["Executive overview"], dependencies=[Depends(require_roles(*ALL_ROLES))])


@router.get("/kpis", response_model=KpiSummary, summary="Headline KPIs with growth vs the previous period")
def kpis(f: FilterParams = Depends(get_filters), db: Session = Depends(get_db)):
    return kpi_service.kpi_summary(db, f)


@router.get("/trend", response_model=list[TrendPoint])
def trend(granularity: Literal["week", "month", "quarter", "year"] = "month",
          f: FilterParams = Depends(get_filters), db: Session = Depends(get_db)):
    return sales_repository.trend(db, f, granularity)


@router.get("/business-units", response_model=list[BreakdownRow])
def business_units(f: FilterParams = Depends(get_filters), db: Session = Depends(get_db)):
    return sales_repository.breakdown(db, f, "business_unit")


@router.get("/regions", response_model=list[BreakdownRow])
def regions(f: FilterParams = Depends(get_filters), db: Session = Depends(get_db)):
    return sales_repository.breakdown(db, f, "region")


@router.get("/alerts", response_model=list[Alert], summary="Key business alerts")
def alerts(limit: int = Query(8, ge=1, le=20), f: FilterParams = Depends(get_filters), db: Session = Depends(get_db)):
    return kpi_service.alerts(db, f, limit)
