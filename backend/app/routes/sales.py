"""Sales analytics (administrators and business analysts)."""
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import ANALYTICS_ROLES, get_filters, get_page, require_roles
from app.database import get_db
from app.repositories import sales_repository
from app.schemas.analytics import BreakdownRow, GrowthRow, ProductPerformance, TrendPoint, YearRow
from app.schemas.common import FilterParams, Page, PageParams

router = APIRouter(prefix="/sales", tags=["Sales analytics"], dependencies=[Depends(require_roles(*ANALYTICS_ROLES))])

Dimension = Literal["region", "business_unit", "category", "subcategory", "channel", "customer_type", "product"]


@router.get("/trend", response_model=list[TrendPoint])
def trend(granularity: Literal["day", "week", "month", "quarter", "year"] = "month",
          f: FilterParams = Depends(get_filters), db: Session = Depends(get_db)):
    return sales_repository.trend(db, f, granularity)


@router.get("/breakdown", response_model=list[BreakdownRow], summary="Revenue/profit grouped by a dimension")
def breakdown(dimension: Dimension = "region", limit: int | None = Query(None, ge=1, le=500),
              f: FilterParams = Depends(get_filters), db: Session = Depends(get_db)):
    return sales_repository.breakdown(db, f, dimension, limit)


@router.get("/growth/monthly", response_model=list[GrowthRow], summary="Month-over-month and year-over-year growth")
def monthly_growth(f: FilterParams = Depends(get_filters), db: Session = Depends(get_db)):
    return sales_repository.monthly_growth(db, f)


@router.get("/growth/yearly", response_model=list[YearRow])
def yearly(f: FilterParams = Depends(get_filters), db: Session = Depends(get_db)):
    return sales_repository.yearly(db, f)


@router.get("/products", response_model=Page[ProductPerformance], summary="Product ranking (best performers)")
def products(sort: Literal["revenue", "profit", "margin", "units", "change"] = "revenue",
             order: Literal["asc", "desc"] = "desc", f: FilterParams = Depends(get_filters),
             page: PageParams = Depends(get_page), db: Session = Depends(get_db)):
    rows, total = sales_repository.product_performance(db, f, sort, order == "desc", page.page_size, page.offset)
    return Page.build(rows, total, page)


@router.get("/products/underperforming", response_model=Page[ProductPerformance],
            summary="Products with the steepest recent revenue decline (last 90 days vs previous 90)")
def underperforming(min_prev_revenue: float = Query(50_000, ge=0, description="Ignore tiny products"),
                    f: FilterParams = Depends(get_filters), page: PageParams = Depends(get_page),
                    db: Session = Depends(get_db)):
    rows, total = sales_repository.product_performance(db, f, "change", False, page.page_size, page.offset,
                                                        min_prev_revenue)
    return Page.build(rows, total, page)
