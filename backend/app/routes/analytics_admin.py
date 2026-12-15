"""Trigger and inspect batch analytics runs."""
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import ADMIN_ONLY, ANALYTICS_ROLES, require_roles
from app.database import get_db
from app.models import AnalyticsRun
from app.services import analytics_job

router = APIRouter(prefix="/analytics", tags=["Analytics jobs"])


def _out(run: AnalyticsRun) -> dict[str, Any]:
    return {c.name: getattr(run, c.name) for c in AnalyticsRun.__table__.columns}


@router.post("/refresh", summary="Recompute segments, forecasts, anomalies and recommendations (admin)")
def refresh(db: Session = Depends(get_db), _=Depends(require_roles(*ADMIN_ONLY))) -> dict[str, Any]:
    return _out(analytics_job.run_all(db))


@router.get("/runs")
def runs(db: Session = Depends(get_db), _=Depends(require_roles(*ANALYTICS_ROLES))) -> list[dict[str, Any]]:
    return [_out(r) for r in db.scalars(select(AnalyticsRun).order_by(AnalyticsRun.id.desc()).limit(20))]
