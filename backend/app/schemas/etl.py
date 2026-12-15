from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class UploadedFileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    original_filename: str
    dataset_type: str
    size_bytes: int
    status: str
    uploaded_at: datetime
    processed_at: datetime | None
    last_error: str | None


class EtlFileResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    file_id: int
    dataset_type: str
    status: str
    rows_read: int
    exact_duplicates_removed: int
    key_duplicates_removed: int
    rows_rejected: int
    rows_loaded: int
    rows_skipped_existing: int
    completeness_before: float | None
    completeness_after: float | None
    validity_before: float | None
    validity_after: float | None
    metrics: dict[str, Any]
    duration_seconds: float | None
    error_message: str | None
    original_filename: str | None = None


class EtlRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    trigger: str
    status: str
    started_at: datetime
    finished_at: datetime | None
    duration_seconds: float | None
    files_processed: int
    files_failed: int
    rows_read: int
    rows_loaded: int
    rows_rejected: int
    duplicates_removed: int
    rows_skipped_existing: int
    error_message: str | None


class EtlLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    logged_at: datetime
    level: str
    step: str
    message: str


class EtlRunDetail(EtlRunOut):
    files: list[EtlFileResultOut]
    logs: list[EtlLogOut]


class RejectedRecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    dataset_type: str
    source_row_number: int
    reason: str
    raw_record: dict[str, Any]


class EtlRunRequest(BaseModel):
    file_ids: list[int] | None = None
    refresh_analytics: bool = True
