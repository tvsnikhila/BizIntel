"""ETL use-cases exposed by the API: upload, run (in background), history, quality."""
from __future__ import annotations

import logging
import tempfile
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.exceptions import ConflictError, NotFoundError, ValidationFailedError
from app.database import SessionLocal
from app.etl.extract import SUPPORTED_EXTENSIONS
from app.etl.pipeline import create_run, execute_run, register_file
from app.models import EtlFileResult, EtlLog, EtlRun, RejectedRecord, UploadedFile
from app.repositories.base import fetch_all
from app.services import analytics_job

logger = logging.getLogger("bizintel.etl")


def save_upload(session: Session, upload: UploadFile, dataset_type: str | None, user_id: int) -> UploadedFile:
    filename = Path(upload.filename or "upload").name
    if Path(filename).suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise ValidationFailedError(f"Unsupported file type for '{filename}'. Upload .csv or .xlsx files.")
    max_bytes = get_settings().max_upload_mb * 1024 * 1024
    with tempfile.NamedTemporaryFile(delete=False, suffix=Path(filename).suffix) as tmp:
        size = 0
        while chunk := upload.file.read(1 << 20):
            size += len(chunk)
            if size > max_bytes:
                tmp.close()
                Path(tmp.name).unlink(missing_ok=True)
                raise ValidationFailedError(f"File exceeds the {get_settings().max_upload_mb} MB limit.")
            tmp.write(chunk)
        tmp_path = Path(tmp.name)
    if size == 0:
        tmp_path.unlink(missing_ok=True)
        raise ValidationFailedError("The uploaded file is empty.")
    try:
        return register_file(session, tmp_path, dataset_type, original_filename=filename, uploaded_by=user_id)
    finally:
        tmp_path.unlink(missing_ok=True)


def list_uploads(session: Session, limit: int, offset: int) -> tuple[list[UploadedFile], int]:
    total = session.scalar(select(func.count()).select_from(UploadedFile)) or 0
    rows = session.scalars(select(UploadedFile).order_by(UploadedFile.id.desc()).limit(limit).offset(offset)).all()
    return rows, total


def start_run(session: Session, trigger: str, user_id: int | None, file_ids: list[int] | None) -> EtlRun:
    running = session.scalar(select(EtlRun).where(EtlRun.status == "RUNNING"))
    if running:
        raise ConflictError(f"ETL run {running.id} is still running. Wait for it to finish.")
    return create_run(session, trigger, user_id)


def execute_in_background(run_id: int, file_ids: list[int] | None, refresh_analytics: bool) -> None:
    """Runs in a FastAPI BackgroundTask with its own DB session."""
    with SessionLocal() as session:
        run = session.get(EtlRun, run_id)
        try:
            execute_run(session, run, file_ids)
        except ConflictError:
            return
        if refresh_analytics and run.rows_loaded > 0:
            analytics_job.run_all(session)


def run_pending_files(trigger: str = "scheduled") -> None:
    """Used by the scheduler: process pending files if there are any."""
    with SessionLocal() as session:
        pending = session.scalar(select(func.count()).select_from(UploadedFile)
                                 .where(UploadedFile.status == "PENDING")) or 0
        if not pending:
            return
        if session.scalar(select(EtlRun).where(EtlRun.status == "RUNNING")):
            return
        run = create_run(session, trigger)
        execute_run(session, run)
        if run.rows_loaded > 0:
            analytics_job.run_all(session)


def list_runs(session: Session, limit: int, offset: int) -> tuple[list[EtlRun], int]:
    total = session.scalar(select(func.count()).select_from(EtlRun)) or 0
    rows = session.scalars(select(EtlRun).order_by(EtlRun.id.desc()).limit(limit).offset(offset)).all()
    return rows, total


def run_detail(session: Session, run_id: int) -> dict:
    run = session.get(EtlRun, run_id)
    if not run:
        raise NotFoundError(f"ETL run {run_id} not found")
    files = session.execute(
        select(EtlFileResult, UploadedFile.original_filename)
        .join(UploadedFile, UploadedFile.id == EtlFileResult.file_id)
        .where(EtlFileResult.run_id == run_id).order_by(EtlFileResult.id)
    ).all()
    logs = session.scalars(select(EtlLog).where(EtlLog.run_id == run_id).order_by(EtlLog.id)).all()
    data = {c.name: getattr(run, c.name) for c in EtlRun.__table__.columns}
    data["files"] = [{**{c.name: getattr(fr, c.name) for c in EtlFileResult.__table__.columns},
                      "original_filename": name} for fr, name in files]
    data["logs"] = logs
    return data


def rejected_records(session: Session, run_id: int | None, reason: str | None, dataset: str | None,
                     limit: int, offset: int) -> tuple[list[RejectedRecord], int]:
    q = select(RejectedRecord)
    if run_id:
        q = q.where(RejectedRecord.run_id == run_id)
    if reason:
        q = q.where(RejectedRecord.reason == reason)
    if dataset:
        q = q.where(RejectedRecord.dataset_type == dataset)
    total = session.scalar(select(func.count()).select_from(q.subquery())) or 0
    rows = session.scalars(q.order_by(RejectedRecord.id).limit(limit).offset(offset)).all()
    return rows, total


def quality_summary(session: Session) -> dict:
    """Latest successful quality report per dataset + totals across all runs."""
    latest = fetch_all(session, """
        SELECT DISTINCT ON (r.dataset_type)
               r.dataset_type, r.run_id, u.original_filename, r.rows_read, r.exact_duplicates_removed,
               r.key_duplicates_removed, r.rows_rejected, r.rows_loaded, r.rows_skipped_existing,
               r.completeness_before, r.completeness_after, r.validity_before, r.validity_after,
               r.metrics, r.duration_seconds
        FROM etl_file_result r JOIN uploaded_file u ON u.id = r.file_id
        WHERE r.status = 'SUCCESS'
        ORDER BY r.dataset_type, r.id DESC
    """)
    totals = fetch_all(session, """
        SELECT COALESCE(SUM(rows_read), 0) AS rows_read, COALESCE(SUM(rows_loaded), 0) AS rows_loaded,
               COALESCE(SUM(rows_rejected), 0) AS rows_rejected,
               COALESCE(SUM(duplicates_removed), 0) AS duplicates_removed,
               COALESCE(SUM(rows_skipped_existing), 0) AS rows_skipped_existing,
               COUNT(*) AS runs, COUNT(*) FILTER (WHERE status = 'SUCCESS') AS successful_runs,
               COUNT(*) FILTER (WHERE status IN ('FAILED', 'PARTIAL')) AS failed_runs
        FROM etl_run
    """)[0]
    reasons = fetch_all(session, """
        SELECT dataset_type, reason, COUNT(*) AS rows FROM etl_rejected_record
        GROUP BY 1, 2 ORDER BY rows DESC
    """)
    pending = session.scalar(select(func.count()).select_from(UploadedFile).where(UploadedFile.status == "PENDING")) or 0
    return {"datasets": latest, "totals": totals, "rejection_reasons": reasons, "pending_files": pending}
