"""ETL pipeline integration tests: cleaning, validation, quality metrics, idempotency, failures."""
import shutil

import pandas as pd
import pytest
from sqlalchemy import func, select

from app.core.exceptions import ConflictError, ETLError, ValidationFailedError
from app.etl.datasets import DATASETS, detect_dataset_type
from app.etl.lookups import Lookups
from app.etl.pipeline import register_file, run_pending
from app.models import EtlFileResult, EtlRun, FactSales, RejectedRecord, UploadedFile


def test_initial_run_succeeded(seeded):
    assert seeded["etl_status"] == "SUCCESS"
    assert seeded["analytics_status"] == "SUCCESS"


def test_every_dataset_loaded(db, seeded):
    results = db.scalars(select(EtlFileResult).where(EtlFileResult.run_id == seeded["etl_run_id"])).all()
    assert {r.dataset_type for r in results} == set(DATASETS)
    assert all(r.status == "SUCCESS" for r in results)


def test_sales_duplicates_and_rejections_match_injected_problems(db, seeded):
    issues = seeded["truth"]["sales_quality_issues_injected"]
    sales = db.scalar(select(EtlFileResult).where(EtlFileResult.run_id == seeded["etl_run_id"],
                                                  EtlFileResult.dataset_type == "sales"))
    assert sales.exact_duplicates_removed >= issues["exact_duplicate_rows"] * 0.9
    assert sales.key_duplicates_removed > 0
    reasons = sales.metrics["rejection_reasons"]
    assert "Unknown product_id" in reasons and "Missing customer_id" in reasons
    assert "Non-positive quantity" in reasons
    # every raw row is accounted for exactly once
    assert sales.rows_read == (sales.exact_duplicates_removed + sales.key_duplicates_removed
                               + sales.rows_rejected + sales.rows_loaded + sales.rows_skipped_existing)
    assert sales.validity_after > sales.validity_before  # cleaning improved quality
    assert sales.completeness_after >= sales.completeness_before
    assert sales.metrics["imputations"]["discount_pct (missing -> 0)"] > 0


def test_rejected_rows_are_stored_with_raw_values(db, seeded):
    rec = db.scalar(select(RejectedRecord).where(RejectedRecord.reason == "Unknown product_id").limit(1))
    assert rec is not None and rec.raw_record["product_id"].startswith("P9")
    assert rec.source_row_number >= 2


def test_measures_computed_correctly(db):
    for row in db.scalars(select(FactSales).limit(200)):
        gross = round(float(row.quantity) * float(row.unit_price), 2)
        assert float(row.gross_amount) == pytest.approx(gross, abs=0.01)
        assert float(row.net_revenue) == pytest.approx(gross * (1 - float(row.discount_pct)), abs=0.02)
        assert float(row.profit) == pytest.approx(float(row.net_revenue) - float(row.cost_amount), abs=0.01)


def test_same_file_cannot_be_ingested_twice(db, raw_dir):
    with pytest.raises(ConflictError):
        register_file(db, raw_dir / "sales_transactions.csv")


def test_incremental_load_skips_existing_rows(db, raw_dir, tmp_path):
    source = pd.read_csv(raw_dir.parent / "sample_uploads" / "new_sales_batch_2026_01.csv", dtype=str)
    # keep rows whose product/customer exist in this (smaller) test dataset
    lk = Lookups.load(db)
    source = source[source["product_id"].isin(lk.product) & source["customer_id"].isin(lk.customer)
                    & source["transaction_id"].str.startswith("TXN9")]  # only genuinely new rows
    existing_ids = db.scalars(select(FactSales.transaction_id).limit(20)).all()
    overlap = source.head(len(existing_ids)).copy()
    overlap["transaction_id"] = existing_ids
    batch = pd.concat([overlap, source.iloc[len(existing_ids):len(existing_ids) + 100]])
    path = tmp_path / "sales_increment.csv"
    batch.to_csv(path, index=False)
    before = db.scalar(select(func.count()).select_from(FactSales))
    register_file(db, path, "sales")
    run = run_pending(db, trigger="test")
    assert run.status == "SUCCESS"
    assert run.rows_skipped_existing == len(existing_ids)
    assert db.scalar(select(func.count()).select_from(FactSales)) == before + run.rows_loaded
    # re-running with nothing pending is a no-op
    assert run_pending(db, trigger="test").status == "NO_DATA"


def test_file_missing_columns_fails_with_clear_message(db, raw_dir, tmp_path):
    path = tmp_path / "broken_sales.csv"
    shutil.copy(raw_dir.parent / "sample_uploads" / "broken_sales_missing_columns.csv", path)
    f = register_file(db, path, "sales")
    run = run_pending(db, trigger="test")
    assert run.status == "FAILED"
    db.refresh(f)
    assert f.status == "FAILED"
    assert "missing required column(s)" in f.last_error and "transaction_date" in f.last_error


def test_failed_file_does_not_block_other_files(db, tmp_path):
    good = tmp_path / "regions_extra.csv"
    pd.DataFrame({"region_code": ["NE"], "region_name": ["North East"]}).to_csv(good, index=False)
    bad = tmp_path / "expenses_bad.csv"
    pd.DataFrame({"foo": [1]}).to_csv(bad, index=False)
    register_file(db, good)
    register_file(db, bad)
    run = run_pending(db, trigger="test")
    assert run.status == "PARTIAL" and run.files_failed == 1
    assert "NE" in Lookups.load(db).region_key


def test_unsupported_extension_and_unknown_type(db, tmp_path):
    p = tmp_path / "data.txt"
    p.write_text("x")
    with pytest.raises(ValidationFailedError):
        register_file(db, p)
    p2 = tmp_path / "mystery.csv"
    p2.write_text("a,b\n1,2\n")
    with pytest.raises(ValidationFailedError):
        register_file(db, p2)


def test_processor_raises_for_empty_frame(db):
    with pytest.raises(ETLError):
        DATASETS["sales"].process(pd.DataFrame(), Lookups.load(db))


def test_detect_dataset_type():
    assert detect_dataset_type("Sales_Transactions_2025.csv") == "sales"
    assert detect_dataset_type("business_units.xlsx") == "business_units"
    assert detect_dataset_type("random.csv") is None


def test_runs_are_logged(db, seeded):
    run = db.get(EtlRun, seeded["etl_run_id"])
    assert run.duration_seconds > 0 and run.finished_at is not None
    assert db.scalar(select(func.count()).select_from(UploadedFile).where(UploadedFile.status == "PROCESSED")) >= 9
