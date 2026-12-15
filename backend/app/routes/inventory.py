"""Inventory, supplier and operational-expense analytics (administrators and analysts)."""
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import ANALYTICS_ROLES, get_filters, get_page, require_roles
from app.database import get_db
from app.repositories import inventory_repository
from app.schemas.common import FilterParams, Page, PageParams

router = APIRouter(prefix="/inventory", tags=["Inventory & operations"],
                   dependencies=[Depends(require_roles(*ANALYTICS_ROLES))])

StockStatus = Literal["Healthy", "Low stock", "Out of stock", "Overstock"]


@router.get("/summary")
def summary(f: FilterParams = Depends(get_filters), db: Session = Depends(get_db)) -> dict[str, Any]:
    data = inventory_repository.summary(db, f)
    turnover = inventory_repository.turnover_by_category(db, f)
    cogs = sum(t["cogs"] or 0 for t in turnover)
    avg_inv = sum(t["avg_inventory_value"] or 0 for t in turnover)
    months = max((t["months"] or 0 for t in turnover), default=0)
    data["annual_inventory_turnover"] = round(cogs / avg_inv * 12 / months, 2) if avg_inv and months else None
    data["operating_expenses"] = inventory_repository.expenses_total(db, f)
    return data


@router.get("/stock", response_model=Page[dict[str, Any]], summary="Current stock levels, cover and stock-out risk")
def stock(status: StockStatus | None = None, risk: Literal["High", "Medium", "Low"] | None = None,
          sort: Literal["days_of_cover", "stock_value", "on_hand", "demand", "product"] = "days_of_cover",
          order: Literal["asc", "desc"] = "asc", search: str | None = Query(None, max_length=60),
          f: FilterParams = Depends(get_filters), page: PageParams = Depends(get_page),
          db: Session = Depends(get_db)):
    rows, total = inventory_repository.stock_levels(db, f, status, risk, sort, order == "desc", page.page_size,
                                                    page.offset, search)
    return Page.build(rows, total, page)


@router.get("/turnover", summary="Inventory turnover by category (annualised COGS / average inventory)")
def turnover(f: FilterParams = Depends(get_filters), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return inventory_repository.turnover_by_category(db, f)


@router.get("/movements", summary="Monthly inventory movements by type")
def movements(f: FilterParams = Depends(get_filters), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return inventory_repository.movements_monthly(db, f)


@router.get("/suppliers", summary="Supplier delivery performance")
def suppliers(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return inventory_repository.supplier_performance(db)


@router.get("/expenses/monthly", summary="Operational expenses by month and category")
def expenses_monthly(f: FilterParams = Depends(get_filters), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return inventory_repository.expenses_monthly(db, f)


@router.get("/expenses/by-region", summary="Expenses vs revenue by region")
def expenses_by_region(f: FilterParams = Depends(get_filters), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return inventory_repository.expenses_by_region(db, f)
