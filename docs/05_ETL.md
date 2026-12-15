# 05 · ETL pipeline

## 1. Workflow
```mermaid
flowchart TD
    A["Upload (UI / API) or CLI / seed"] --> B{"SHA-256 already<br/>registered?"}
    B -- yes --> X["409 Conflict<br/>duplicate ingestion prevented"]
    B -- no --> C["Copy to data/landing<br/>uploaded_file = PENDING"]
    C --> D["POST /etl/run (manual)<br/>or APScheduler (scheduled)"]
    D --> L{"pg_try_advisory_lock"}
    L -- busy --> Y["409: another run in progress"]
    L -- acquired --> E["Order pending files:<br/>regions → BUs → channels → suppliers →<br/>products → customers → sales → inventory → expenses"]
    E --> F["For each file (own SAVEPOINT)"]
    F --> G["EXTRACT<br/>read CSV/XLSX as text"]
    G --> H{"Required columns<br/>present?"}
    H -- no --> Z["File FAILED<br/>message lists missing + found columns"]
    H -- yes --> I["TRANSFORM<br/>trim · null tokens · dedupe exact rows & keys ·<br/>parse dates/money/% · standardise text · impute"]
    I --> J["VALIDATE<br/>business rules → one reason per bad row"]
    J --> K["LOAD<br/>dim: upsert (SCD1) · fact: insert new keys only<br/>ensure dim_date rows"]
    K --> M["Save quality report, rejected rows, logs<br/>file = PROCESSED"]
    Z --> N
    M --> N{"More files?"}
    N -- yes --> F
    N -- no --> O["Run status: SUCCESS / PARTIAL / FAILED / NO_DATA<br/>duration, totals"]
    O --> P["Analytics refresh (if rows loaded):<br/>segments, forecasts, anomalies, recommendations"]
```

## 2. Datasets and rules
| Dataset | Natural key | Cleaning / imputation | Rejected when |
|---|---|---|---|
| regions, business_units, sales_channels | code | upper-case codes, title-case names | missing name |
| suppliers (Excel) | supplier_id | numeric lead time | lead time ≤ 0 / non-numeric |
| products | product_id | category spelling standardised (`"ELECTRONICS "` → `Electronics`), currency strings parsed, missing subcategory → `Unspecified` | unknown business unit/supplier, price ≤ 0, negative cost |
| customers | customer_id | email trimmed + lower-cased, customer type & region standardised, mixed date formats | invalid email, unknown region/type |
| sales | transaction_id | dates in 3+ formats, `₹1,299.00` → 1299, discount `15%`/`15` → 0.15, **missing discount → 0**, **missing region → customer's home region**, region/channel spellings mapped to codes; revenue, cost, profit computed | missing/unknown customer or product, quantity missing/≤0/fractional, price ≤ 0, discount outside [0,1), date unparseable or outside 2015-01-01..today |
| inventory | movement_id | type standardised, **sign corrected** (receipts +, shipments −), **missing unit cost → product cost**, delay = actual − expected date | unknown product/supplier/type, zero quantity |
| expenses (Excel) | expense_id | region/BU given as code or name, category standardised, currency strings | amount ≤ 0, unknown region/BU/category |

Rules for dates: accepted formats are `YYYY-MM-DD`, `DD/MM/YYYY`, `DD-Mon-YYYY`, `DD-MM-YYYY`,
`YYYY/MM/DD`, `DD Mon YYYY`, `Mon DD, YYYY`. Slash dates are **day-first** (documented assumption).

Duplicate policy: exact duplicate rows are dropped; for repeated business keys with different values the
**first** occurrence wins (the source system's original record) and the count is reported.

## 3. Data-quality metrics (per file, stored in `etl_file_result`)
| Metric | Definition |
|---|---|
| rows_read | data rows in the file |
| exact_duplicates_removed / key_duplicates_removed | see policy above |
| rows_rejected | rows failing ≥ 1 rule (first failing rule recorded) |
| rows_loaded | new rows written (dimensions: rows upserted) |
| rows_skipped_existing | fact rows whose key already exists (incremental load) |
| completeness_before / after | % non-null cells in required columns, raw vs cleaned valid rows |
| validity_before | % of raw rows that pass every rule **as received** (no duplicates, no fixes, no imputation needed) |
| validity_after | % of de-duplicated rows that pass every rule after cleaning |
| metrics.imputations / format_fixes / rejection_reasons | counts per type |

Every row is accounted for: `rows_read = duplicates + rejected + loaded + skipped` (tested).

## 4. Incremental loading & idempotency
* Facts are insert-only keyed on natural IDs; existing keys are counted as *skipped*. Re-running a load never
  duplicates data, and new files can contain overlapping rows safely
  (demo: `data/sample_uploads/new_sales_batch_2026_01.csv` – 1,500 new rows + 50 already loaded).
* Identical files are blocked by SHA-256.
* `ON CONFLICT DO NOTHING` is a final safety net if two writers raced.

## 5. Failure handling
* Unreadable file, wrong extension, empty file, missing columns → `ETLError` with a readable message;
  the file is marked `FAILED`, its SAVEPOINT is rolled back, other files continue (run = `PARTIAL`).
* Database errors in one file are caught the same way.
* Unexpected errors mark the run `FAILED` (never left `RUNNING`) and release the lock.
* Failed files can be retried after correction by re-uploading.

## 6. Running the ETL
| How | Command |
|---|---|
| UI | Data Management → Upload → **Run ETL on pending files** (polls status) |
| API | `POST /api/v1/etl/run` (202, background) or `?wait=true` (synchronous) |
| CLI | `python scripts/run_etl.py --register-dir ../data/raw` |
| Scheduled | set `ETL_SCHEDULE_MINUTES=60` → processes pending landing files hourly |
| Seed | `python scripts/seed.py` (first start in Docker) |

## 7. Measured results on the full synthetic dataset
See [`IMPACT_REPORT.md`](IMPACT_REPORT.md#1-etl-volume-speed-and-data-quality): 84,400 source rows read,
1,232 duplicates removed, 586 invalid rows rejected and kept for review, 82,582 rows loaded in about 20–25 s (varies by run);
sales validity rose from 5.08 % (as received) to 98.84 % (after cleaning).
