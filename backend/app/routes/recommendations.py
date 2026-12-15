"""Business recommendations (all roles can read; all roles can update status)."""
from typing import Literal

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.deps import ALL_ROLES, require_roles
from app.core.exceptions import NotFoundError, ValidationFailedError
from app.database import get_db
from app.models import Recommendation
from app.schemas.analytics import RecommendationOut, RecommendationStatusUpdate

router = APIRouter(prefix="/recommendations", tags=["Business recommendations"],
                   dependencies=[Depends(require_roles(*ALL_ROLES))])

STATUSES = {"OPEN", "ACKNOWLEDGED", "IN_PROGRESS", "DONE", "DISMISSED"}


@router.get("", response_model=list[RecommendationOut])
def list_recommendations(priority: Literal["High", "Medium", "Low"] | None = None, category: str | None = None,
                         status: str | None = None, db: Session = Depends(get_db)):
    q = select(Recommendation)
    if priority:
        q = q.where(Recommendation.priority == priority)
    if category:
        q = q.where(Recommendation.category == category)
    if status:
        q = q.where(Recommendation.status == status.upper())
    order = func.array_position(["High", "Medium", "Low"], Recommendation.priority)
    return db.scalars(q.order_by(order, Recommendation.priority_score.desc())).all()


@router.patch("/{rec_id}", response_model=RecommendationOut, summary="Update workflow status (e.g. ACKNOWLEDGED)")
def update_status(rec_id: int, payload: RecommendationStatusUpdate, db: Session = Depends(get_db)):
    status = payload.status.upper()
    if status not in STATUSES:
        raise ValidationFailedError(f"status must be one of {sorted(STATUSES)}")
    rec = db.get(Recommendation, rec_id)
    if not rec:
        raise NotFoundError(f"Recommendation {rec_id} not found")
    rec.status = status
    db.commit()
    return rec
