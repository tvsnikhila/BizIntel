"""File uploads and ETL execution.

Admins upload files and run ETL; analysts may read run history and data quality.
"""
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.core.deps import ADMIN_ONLY, ANALYTICS_ROLES, get_page, require_roles
from app.core.exceptions import NotFoundError
from app.database import get_db
from app.etl.datasets import DATASETS
from app.etl.pipeline import execute_run
from app.models import EtlRun, User
from app.schemas.common import Page, PageParams
from app.schemas.etl import EtlRunDetail, EtlRunOut, EtlRunRequest, RejectedRecordOut, UploadedFileOut
from app.services import analytics_job, etl_service

router = APIRouter(tags=["Data management (ETL)"])


@router.get("/uploads/dataset-types", summary="Dataset types accepted by the ETL pipeline")
def dataset_types(_=Depends(require_roles(*ANALYTICS_ROLES))) -> list[dict[str, Any]]:
    return [{"name": p.name, "label": p.label, "required_columns": p.required_columns,
             "optional_columns": p.optional_columns, "load_order": p.order} for p in DATASETS.values()]


@router.post("/uploads", response_model=UploadedFileOut, status_code=status.HTTP_201_CREATED,
             summary="Upload a CSV or Excel file into the landing area (admin)")
def upload(file: UploadFile = File(...), dataset_type: str | None = Form(None),
           db: Session = Depends(get_db), user: User = Depends(require_roles(*ADMIN_ONLY))):
    return etl_service.save_upload(db, file, dataset_type, user.id)


@router.get("/uploads", response_model=Page[UploadedFileOut])
def list_uploads(page: PageParams = Depends(get_page), db: Session = Depends(get_db),
                 _=Depends(require_roles(*ANALYTICS_ROLES))):
    rows, total = etl_service.list_uploads(db, page.page_size, page.offset)
    return Page.build(rows, total, page)


@router.post("/etl/run", response_model=EtlRunOut, status_code=status.HTTP_202_ACCEPTED,
             summary="Process pending files (runs in the background unless wait=true)")
def run_etl(background: BackgroundTasks, payload: EtlRunRequest | None = None,
            wait: bool = Query(False, description="Run synchronously and return the finished run"),
            db: Session = Depends(get_db), user: User = Depends(require_roles(*ADMIN_ONLY))):
    payload = payload or EtlRunRequest()
    run = etl_service.start_run(db, "manual", user.id, payload.file_ids)
    if wait:
        execute_run(db, run, payload.file_ids)
        if payload.refresh_analytics and run.rows_loaded > 0:
            analytics_job.run_all(db)
        db.refresh(run)
        return run
    background.add_task(etl_service.execute_in_background, run.id, payload.file_ids, payload.refresh_analytics)
    return run


@router.get("/etl/runs", response_model=Page[EtlRunOut], summary="ETL execution history")
def list_runs(page: PageParams = Depends(get_page), db: Session = Depends(get_db),
              _=Depends(require_roles(*ANALYTICS_ROLES))):
    rows, total = etl_service.list_runs(db, page.page_size, page.offset)
    return Page.build(rows, total, page)


@router.get("/etl/runs/{run_id}", response_model=EtlRunDetail, summary="Run details: per-file quality + logs")
def run_detail(run_id: int, db: Session = Depends(get_db), _=Depends(require_roles(*ANALYTICS_ROLES))):
    return etl_service.run_detail(db, run_id)


@router.get("/etl/rejected", response_model=Page[RejectedRecordOut], summary="Rows that failed validation")
def rejected(run_id: int | None = None, reason: str | None = None, dataset_type: str | None = None,
             page: PageParams = Depends(get_page), db: Session = Depends(get_db),
             _=Depends(require_roles(*ANALYTICS_ROLES))):
    rows, total = etl_service.rejected_records(db, run_id, reason, dataset_type, page.page_size, page.offset)
    return Page.build(rows, total, page)


@router.get("/etl/quality", summary="Latest data-quality metrics per dataset")
def quality(db: Session = Depends(get_db), _=Depends(require_roles(*ANALYTICS_ROLES))) -> dict[str, Any]:
    return etl_service.quality_summary(db)


@router.get("/etl/runs/{run_id}/status", summary="Lightweight status for polling")
def run_status(run_id: int, db: Session = Depends(get_db), _=Depends(require_roles(*ANALYTICS_ROLES))) -> dict[str, Any]:
    run = db.get(EtlRun, run_id)
    if not run:
        raise NotFoundError(f"ETL run {run_id} not found")
    return {"id": run.id, "status": run.status, "rows_loaded": run.rows_loaded, "files_processed": run.files_processed}
