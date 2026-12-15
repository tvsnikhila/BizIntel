"""Forecasts and model evaluation (administrators and analysts)."""
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import ANALYTICS_ROLES, require_roles
from app.database import get_db
from app.schemas.analytics import ForecastResponse, ModelEvaluationOut
from app.services import forecast_service

router = APIRouter(prefix="/forecast", tags=["Forecasting"], dependencies=[Depends(require_roles(*ANALYTICS_ROLES))])


@router.get("/scopes", summary="Which forecasts are available")
def scopes(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return forecast_service.available_scopes(db)


@router.get("", response_model=ForecastResponse, summary="Historical, back-test and future values for one series")
def forecast(forecast_type: Literal["revenue", "demand"] = "revenue",
             scope_type: Literal["total", "region", "business_unit", "category"] = "total",
             scope_value: str = Query("All", max_length=80), db: Session = Depends(get_db)):
    return forecast_service.get_forecast(db, forecast_type, scope_type, scope_value)


@router.get("/evaluations", response_model=list[ModelEvaluationOut], summary="MAE / RMSE / MAPE for every model and series")
def evaluations(db: Session = Depends(get_db)):
    return forecast_service.all_evaluations(db)


@router.get("/accuracy", summary="Selected model vs seasonal-naive baseline per series")
def accuracy(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return forecast_service.accuracy_summary(db)
