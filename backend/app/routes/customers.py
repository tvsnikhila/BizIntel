"""Customer analytics (administrators and business analysts)."""
from typing import Any, Literal

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import ANALYTICS_ROLES, get_filters, get_page, require_roles
from app.database import get_db
from app.repositories import customer_repository
from app.schemas.common import FilterParams, Page, PageParams

router = APIRouter(prefix="/customers", tags=["Customer analytics"],
                   dependencies=[Depends(require_roles(*ANALYTICS_ROLES))])


@router.get("/summary", summary="Active/new/repeat customers, repeat purchase rate, average CLV")
def summary(f: FilterParams = Depends(get_filters), db: Session = Depends(get_db)) -> dict[str, Any]:
    return customer_repository.summary(db, f)


@router.get("/retention", summary="Monthly retention rate")
def retention(f: FilterParams = Depends(get_filters), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return customer_repository.retention_monthly(db, f)


@router.get("/cohorts", summary="Cohort retention table (first-purchase month x months since)")
def cohorts(f: FilterParams = Depends(get_filters), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return customer_repository.cohorts(db, f)


@router.get("/segments", summary="RFM segment summary")
def segments(f: FilterParams = Depends(get_filters), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return customer_repository.segment_summary(db, f)


@router.get("/clusters", summary="K-Means cluster profiles")
def clusters(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return customer_repository.cluster_summary(db)


@router.get("/rfm-grid", summary="Customer counts by recency score x frequency score")
def rfm_grid(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return customer_repository.rfm_grid(db)


@router.get("/top", response_model=Page[dict[str, Any]], summary="High-value customers")
def top(sort: Literal["revenue", "orders", "clv", "profit"] = "revenue", segment: str | None = None,
        f: FilterParams = Depends(get_filters), page: PageParams = Depends(get_page), db: Session = Depends(get_db)):
    rows, total = customer_repository.top_customers(db, f, sort, page.page_size, page.offset, segment)
    return Page.build(rows, total, page)


@router.get("/behavior", summary="Purchasing behaviour: weekday, channel mix, basket size, purchase gaps")
def behavior(f: FilterParams = Depends(get_filters), db: Session = Depends(get_db)) -> dict[str, Any]:
    return customer_repository.behavior(db, f)
