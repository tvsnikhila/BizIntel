"""ETL orchestration: register files, run the pipeline, record logs & quality.

Flow for one run:

    pending files (status=PENDING) --sorted by dependency order-->
      for each file:  EXTRACT -> TRANSFORM/VALIDATE -> LOAD  (inside a SAVEPOINT)
         success -> file PROCESSED, quality report saved, rejected rows saved
         failure -> savepoint rolled back, file FAILED with a readable message
    run status = SUCCESS | PARTIAL (some files failed) | FAILED | NO_DATA

A PostgreSQL advisory lock guarantees only one ETL run executes at a time.
"""
from __future__ import annotations

import hashlib
import logging
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.exceptions import ConflictError, ETLError, ValidationFailedError
from app.database import engine
from app.etl.datasets import DATASETS, detect_dataset_type
from app.etl.extract import SUPPORTED_EXTENSIONS, read_source_file
from app.etl.load import ensure_date_dimension, load_records, to_records
from app.etl.lookups import Lookups
from app.models import EtlFileResult, EtlLog, EtlRun, RejectedRecord, UploadedFile

logger = logging.getLogger("bizintel.etl")
ETL_LOCK_ID = 774_211  # arbitrary constant used for pg_try_advisory_lock


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def register_file(session: Session, source_path: Path, dataset_type: str | None = None,
                  original_filename: str | None = None, uploaded_by: int | None = None,
                  copy_to_landing: bool = True) -> UploadedFile:
    """Put a file in the landing area and record it as PENDING.

    Raises ConflictError if the exact same content was registered before
    (prevents duplicate ingestion of the same file).
    """
    source_path = Path(source_path)
    original_filename = original_filename or source_path.name
    if source_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise ValidationFailedError(
            f"Unsupported file type '{source_path.suffix}'. Upload a CSV or Excel (.xlsx) file."
        )
    dataset_type = dataset_type or detect_dataset_type(original_filename)
    if dataset_type not in DATASETS:
        raise ValidationFailedError(
            "Could not determine the dataset type. Choose one of: " + ", ".join(DATASETS),
            {"allowed_dataset_types": list(DATASETS)},
        )
    digest = sha256_of(source_path)
    existing = session.scalar(select(UploadedFile).where(UploadedFile.sha256 == digest))
    if existing:
        raise ConflictError(
            f"This file was already uploaded as '{existing.original_filename}' (id {existing.id}, "
            f"status {existing.status}). Duplicate ingestion prevented.",
            {"existing_file_id": existing.id},
        )
    landing = get_settings().landing_dir
    landing.mkdir(parents=True, exist_ok=True)
    stored = source_path
    if copy_to_landing:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
        stored = landing / f"{stamp}_{digest[:8]}_{Path(original_filename).name}"
        shutil.copyfile(source_path, stored)
    record = UploadedFile(
        original_filename=original_filename, stored_path=str(stored), dataset_type=dataset_type,
        sha256=digest, size_bytes=stored.stat().st_size, status="PENDING", uploaded_by=uploaded_by,
    )
    session.add(record)
    session.commit()
    logger.info("file_registered", extra={"file_id": record.id, "dataset": dataset_type, "file": original_filename})
    return record


class _RunLogger:
    """Writes log lines both to the etl_log table and to structured stdout logs."""

    def __init__(self, session: Session, run_id: int):
        self.session, self.run_id = session, run_id

    def __call__(self, step: str, message: str, level: str = "INFO", **extra):
        self.session.add(EtlLog(run_id=self.run_id, step=step, level=level, message=message))
        logger.log(getattr(logging, level), message, extra={"run_id": self.run_id, "step": step, **extra})


def create_run(session: Session, trigger: str, user_id: int | None = None) -> EtlRun:
    run = EtlRun(trigger=trigger, status="RUNNING", triggered_by=user_id)
    session.add(run)
    session.commit()
    return run


def pending_file_count(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(UploadedFile).where(UploadedFile.status == "PENDING")) or 0


def execute_run(session: Session, run: EtlRun, file_ids: list[int] | None = None) -> EtlRun:
    """Process pending files for an already-created run. Never raises for file errors."""
    # The lock is held on a dedicated connection for the whole run: the ORM session
    # commits several times and may switch pooled connections in between.
    lock_conn = engine.connect()
    got_lock = lock_conn.execute(text("SELECT pg_try_advisory_lock(:id)"), {"id": ETL_LOCK_ID}).scalar()
    if not got_lock:
        lock_conn.close()
        run.status, run.error_message = "FAILED", "Another ETL run is in progress; try again shortly."
        run.finished_at = datetime.now(timezone.utc)
        session.commit()
        raise ConflictError(run.error_message)
    started = time.perf_counter()
    log = _RunLogger(session, run.id)
    try:
        query = select(UploadedFile).where(UploadedFile.status.in_(["PENDING", "FAILED"] if file_ids else ["PENDING"]))
        if file_ids:
            query = query.where(UploadedFile.id.in_(file_ids))
        files = list(session.scalars(query))
        files.sort(key=lambda f: (DATASETS[f.dataset_type].order if f.dataset_type in DATASETS else 99, f.id))
        if not files:
            log("start", "No pending files to process.")
            run.status = "NO_DATA"
            return run
        log("start", f"ETL run started ({run.trigger}); {len(files)} file(s) queued: "
                     + ", ".join(f"{f.original_filename} [{f.dataset_type}]" for f in files))
        lookups = Lookups.load(session)
        for f in files:
            ok = _process_file(session, run, f, lookups, log)
            run.files_processed += 1
            run.files_failed += 0 if ok else 1
            if ok and DATASETS[f.dataset_type].upsert:
                lookups = Lookups.load(session)  # new dimension members become available to facts
            session.commit()
        if run.files_failed == 0:
            run.status = "SUCCESS"
        elif run.files_failed == run.files_processed:
            run.status = "FAILED"
            run.error_message = "All files failed. See the per-file errors."
        else:
            run.status = "PARTIAL"
            run.error_message = f"{run.files_failed} of {run.files_processed} file(s) failed."
        log("finish", f"ETL run finished with status {run.status}: loaded {run.rows_loaded:,} rows, "
                      f"rejected {run.rows_rejected:,}, removed {run.duplicates_removed:,} duplicates, "
                      f"skipped {run.rows_skipped_existing:,} already-loaded rows.")
        return run
    except Exception as exc:  # unexpected failure: record it, never leave the run RUNNING
        session.rollback()
        run.status, run.error_message = "FAILED", f"Unexpected error: {exc}"
        log("error", run.error_message, level="ERROR")
        return run
    finally:
        run.finished_at = datetime.now(timezone.utc)
        run.duration_seconds = round(time.perf_counter() - started, 3)
        session.commit()
        lock_conn.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": ETL_LOCK_ID})
        lock_conn.close()


def _process_file(session: Session, run: EtlRun, f: UploadedFile, lookups: Lookups, log) -> bool:
    processor = DATASETS[f.dataset_type]
    t0 = time.perf_counter()
    f.status = "PROCESSING"
    result_row = EtlFileResult(run_id=run.id, file_id=f.id, dataset_type=f.dataset_type, status="FAILED", metrics={})
    savepoint = session.begin_nested()
    try:
        log("extract", f"Reading {f.original_filename}")
        raw = read_source_file(Path(f.stored_path))
        log("transform", f"Validating & cleaning {len(raw):,} rows of {processor.label}")
        tr = processor.process(raw, lookups)

        dates = tr.records["_date"].dropna() if "_date" in tr.records else []
        if len(dates):
            ensure_date_dimension(session, min(dates), max(dates))
        loaded, skipped = load_records(session, processor.target_table, processor.target_key,
                                       to_records(tr.records), processor.upsert, run.id)
        # Store rejected rows for review (raw values as received)
        rejected_rows = [
            RejectedRecord(run_id=run.id, file_id=f.id, dataset_type=f.dataset_type,
                           source_row_number=int(idx), reason=str(row["_reason"]),
                           raw_record={k: (None if v != v else str(v)) for k, v in row.drop("_reason").items()})
            for idx, row in tr.rejected.iterrows()
        ]
        session.add_all(rejected_rows)
        savepoint.commit()

        duplicates = tr.exact_duplicates + tr.key_duplicates
        result_row.status = "SUCCESS"
        result_row.rows_read, result_row.rows_loaded = tr.rows_read, loaded
        result_row.exact_duplicates_removed, result_row.key_duplicates_removed = tr.exact_duplicates, tr.key_duplicates
        result_row.rows_rejected, result_row.rows_skipped_existing = len(tr.rejected), skipped
        result_row.completeness_before, result_row.completeness_after = tr.completeness_before, tr.completeness_after
        result_row.validity_before, result_row.validity_after = tr.validity_before, tr.validity_after
        result_row.metrics = tr.metrics
        run.rows_read += tr.rows_read
        run.rows_loaded += loaded
        run.rows_rejected += len(tr.rejected)
        run.duplicates_removed += duplicates
        run.rows_skipped_existing += skipped
        f.status, f.processed_at, f.last_error = "PROCESSED", datetime.now(timezone.utc), None
        log("load", f"{f.original_filename}: read {tr.rows_read:,}, duplicates removed {duplicates:,}, "
                    f"rejected {len(tr.rejected):,}, loaded {loaded:,}, skipped existing {skipped:,}")
        return True
    except ETLError as exc:
        savepoint.rollback()
        f.status, f.last_error = "FAILED", exc.message
        result_row.error_message = exc.message
        log("error", f"{f.original_filename}: {exc.message}", level="ERROR")
        return False
    except Exception as exc:
        savepoint.rollback()
        msg = f"Database or processing error while loading {f.original_filename}: {exc.__class__.__name__}: {exc}"
        f.status, f.last_error = "FAILED", msg[:2000]
        result_row.error_message = msg[:2000]
        log("error", msg[:2000], level="ERROR")
        return False
    finally:
        result_row.duration_seconds = round(time.perf_counter() - t0, 3)
        session.add(result_row)


def run_pending(session: Session, trigger: str = "manual", user_id: int | None = None,
                file_ids: list[int] | None = None) -> EtlRun:
    run = create_run(session, trigger, user_id)
    return execute_run(session, run, file_ids)
