"""Detected anomalies (administrators and analysts)."""
from typing import Any, Literal

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.deps import ANALYTICS_ROLES, get_page, require_roles
from app.database import get_db
from app.models import Anomaly
from app.schemas.analytics import AnomalyOut
from app.schemas.common import Page, PageParams

router = APIRouter(prefix="/anomalies", tags=["Anomaly detection"],
                   dependencies=[Depends(require_roles(*ANALYTICS_ROLES))])


@router.get("", response_model=Page[AnomalyOut])
def list_anomalies(domain: Literal["sales", "expenses", "inventory"] | None = None,
                   severity: Literal["High", "Medium", "Low"] | None = None,
                   page: PageParams = Depends(get_page), db: Session = Depends(get_db)):
    q = select(Anomaly)
    if domain:
        q = q.where(Anomaly.domain == domain)
    if severity:
        q = q.where(Anomaly.severity == severity)
    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    severity_order = func.array_position(["High", "Medium", "Low"], Anomaly.severity)
    rows = db.scalars(q.order_by(severity_order, Anomaly.anomaly_date.desc()).limit(page.page_size)
                      .offset(page.offset)).all()
    return Page.build(rows, total, page)


@router.get("/summary")
def summary(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.execute(select(Anomaly.domain, Anomaly.severity, func.count()).group_by(Anomaly.domain, Anomaly.severity))
    return [{"domain": d, "severity": s, "count": c} for d, s, c in rows]
