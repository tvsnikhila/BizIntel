"""Custom reports with CSV / Excel export (administrators and analysts)."""
from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.deps import ANALYTICS_ROLES, get_filters, require_roles
from app.database import get_db
from app.models import User
from app.schemas.common import FilterParams
from app.services import report_service

router = APIRouter(prefix="/reports", tags=["Reports & exports"])

ReportType = Literal["sales_summary", "product_performance", "customer_value", "inventory_status", "expense_summary"]


class ReportRequest(BaseModel):
    report_type: ReportType = "sales_summary"
    group_by: list[str] = Field(default_factory=lambda: ["month"])
    filters: FilterParams = Field(default_factory=FilterParams)
    preview_rows: int = Field(200, ge=1, le=2000)


@router.get("/types")
def report_types(_=Depends(require_roles(*ANALYTICS_ROLES))) -> dict[str, Any]:
    return {"report_types": report_service.REPORT_TYPES, "sales_group_by": list(report_service.SALES_GROUPS)}


@router.post("/preview", summary="Run a report and return the first rows as JSON")
def preview(req: ReportRequest, db: Session = Depends(get_db),
            user: User = Depends(require_roles(*ANALYTICS_ROLES))) -> dict[str, Any]:
    rows, duration_ms = report_service.run_report(db, req.report_type, req.filters, req.group_by, "json", user.id)
    columns = list(rows[0].keys()) if rows else []
    return {"report_type": req.report_type, "columns": columns, "rows": rows[:req.preview_rows],
            "total_rows": len(rows), "duration_ms": duration_ms}


@router.get("/export", summary="Download a report as CSV or Excel")
def export(report_type: ReportType = "sales_summary", format: Literal["csv", "xlsx"] = "csv",
           group_by: list[str] = Query(default=["month"]), f: FilterParams = Depends(get_filters),
           db: Session = Depends(get_db), user: User = Depends(require_roles(*ANALYTICS_ROLES))):
    rows, _ = report_service.run_report(db, report_type, f, group_by, format, user.id)
    stamp = date.today().strftime("%Y%m%d")
    if format == "csv":
        return Response(report_service.to_csv_bytes(rows), media_type="text/csv",
                        headers={"Content-Disposition": f'attachment; filename="bizintel_{report_type}_{stamp}.csv"'})
    return Response(report_service.to_excel_bytes(rows, report_type, f),
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="bizintel_{report_type}_{stamp}.xlsx"'})
