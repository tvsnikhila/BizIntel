"""Reproducible project-impact measurements.

Everything reported here is MEASURED by running the real code on this machine;
nothing is estimated or typed in by hand. The output is written to
docs/IMPACT_REPORT.md and docs/metrics/impact_metrics.json.

What it does (on a SEPARATE, throw-away database so your demo data is untouched):
  1. drop & migrate the measurement database
  2. register the raw synthetic files and time the full ETL run
  3. time the analytics job (segmentation, forecasting, anomalies, recommendations)
  4. collect data-quality before/after metrics from the ETL quality reports
  5. time API endpoints (in-process TestClient, N requests each, p50/p95)
  6. compare report generation: warehouse query vs a "spreadsheet-style" baseline
     that re-reads and re-cleans the raw files with pandas every time
  7. read forecast accuracy from model_evaluation and test coverage from
     docs/metrics/coverage.json (run pytest with --cov-report=json first)

Usage (from backend/):
    MEASURE_DATABASE_URL=postgresql+psycopg2://user:pw@localhost:5432/bizintel_measure \
        python scripts/measure_impact.py --runs 20
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
sys.path.insert(0, str(BACKEND))


def _configure_env():
    url = os.environ.get("MEASURE_DATABASE_URL")
    if not url:
        sys.exit("Set MEASURE_DATABASE_URL to a dedicated (throw-away) database.")
    os.environ["DATABASE_URL"] = url
    os.environ.setdefault("JWT_SECRET_KEY", "measurement-only-secret-key-123456")
    os.environ["LOG_LEVEL"] = "WARNING"
    os.environ["ETL_SCHEDULE_MINUTES"] = "0"


def baseline_spreadsheet_report(raw: Path):
    """What an analyst does today with disconnected files: load, clean, join, pivot.

    Produces revenue by month x region for 2025 - the same report the platform
    serves from the warehouse.
    """
    import pandas as pd

    from app.etl import cleaning as c

    sales = pd.read_csv(raw / "sales_transactions.csv", dtype=str)
    products = pd.read_csv(raw / "products.csv", dtype=str)
    customers = pd.read_csv(raw / "customers.csv", dtype=str)
    sales = sales.drop_duplicates().drop_duplicates(subset=["transaction_id"])
    sales["date"] = sales["transaction_date"].map(c.parse_date_value)
    sales["qty"] = pd.to_numeric(sales["quantity"], errors="coerce")
    sales["price"] = sales["unit_price"].map(c.parse_number)
    sales["disc"] = sales["discount_pct"].map(lambda v: c.parse_discount(v)[0]).fillna(0)
    sales = sales[(sales["qty"] > 0) & (sales["price"] > 0) & sales["date"].notna()]
    sales = sales[sales["product_id"].isin(products["product_id"]) & sales["customer_id"].notna()]
    cust_region = customers.drop_duplicates("customer_id").set_index("customer_id")["region_code"]
    sales["region"] = sales["region"].str.strip().str.upper().fillna(sales["customer_id"].str.strip().map(cust_region))
    sales["revenue"] = sales["qty"] * sales["price"] * (1 - sales["disc"])
    sales = sales[sales["date"].map(lambda d: d.year == 2025)]
    sales["month"] = sales["date"].map(lambda d: d.strftime("%Y-%m"))
    return sales.pivot_table(index="month", columns="region", values="revenue", aggfunc="sum")


def timed(fn, *args, **kwargs):
    t0 = time.perf_counter()
    out = fn(*args, **kwargs)
    return out, time.perf_counter() - t0


def pct(values, q):
    values = sorted(values)
    k = (len(values) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(values) - 1)
    return values[lo] + (values[hi] - values[lo]) * (k - lo)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=20, help="requests per endpoint / report repetitions")
    ap.add_argument("--raw", type=Path, default=REPO / "data" / "raw")
    args = ap.parse_args()
    _configure_env()

    from alembic import command
    from alembic.config import Config
    from fastapi.testclient import TestClient
    from sqlalchemy import text

    from app.database import SessionLocal, engine
    from app.etl.pipeline import run_pending
    from app.main import app
    from app.repositories.base import fetch_all
    from app.schemas.common import FilterParams
    from app.services import analytics_job, report_service, user_service
    from scripts.run_etl import register_directory

    if not (args.raw / "sales_transactions.csv").exists():
        from scripts.generate_data import generate
        generate(args.raw)

    # 1. fresh schema
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    command.upgrade(cfg, "head")

    results: dict = {"measured_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                     "environment": {"python": platform.python_version(), "platform": platform.platform(),
                                     "cpu_count": os.cpu_count()}}
    with SessionLocal() as db:
        user_service.ensure_user(db, "measure@bizintel.local", "Measure@12345", "Measurement", "admin")
        register_directory(db, args.raw)
        # 2. ETL
        run, _ = timed(run_pending, db, "measurement")
        files = fetch_all(db, """
            SELECT dataset_type, rows_read, exact_duplicates_removed, key_duplicates_removed, rows_rejected,
                   rows_loaded, completeness_before, completeness_after, validity_before, validity_after,
                   duration_seconds, metrics FROM etl_file_result WHERE run_id = :r ORDER BY id""", {"r": run.id})
        results["etl"] = {
            "status": run.status, "duration_seconds": run.duration_seconds, "files": run.files_processed,
            "rows_read": run.rows_read, "rows_loaded": run.rows_loaded, "rows_rejected": run.rows_rejected,
            "duplicates_removed": run.duplicates_removed,
            "rows_per_second": round(run.rows_read / run.duration_seconds, 1) if run.duration_seconds else None,
            "per_dataset": files,
        }
        # 3. analytics
        a_run, _ = timed(analytics_job.run_all, db)
        results["analytics"] = {"status": a_run.status, "duration_seconds": a_run.duration_seconds,
                                "summary": a_run.summary}
        # 7a. forecast accuracy
        results["forecast_accuracy"] = fetch_all(db, """
            WITH sel AS (SELECT * FROM model_evaluation WHERE is_selected = 1),
                 base AS (SELECT * FROM model_evaluation WHERE model_name = 'seasonal_naive')
            SELECT sel.forecast_type, sel.scope_type, sel.scope_value, sel.model_name, sel.test_start, sel.test_end,
                   ROUND(sel.mae::numeric, 2) AS mae, ROUND(sel.rmse::numeric, 2) AS rmse,
                   ROUND(sel.mape::numeric, 2) AS mape, ROUND(base.mae::numeric, 2) AS baseline_mae,
                   ROUND(base.mape::numeric, 2) AS baseline_mape,
                   ROUND((100 * (base.mae - sel.mae) / base.mae)::numeric, 2) AS mae_improvement_pct
            FROM sel JOIN base USING (forecast_type, scope_type, scope_value)
            ORDER BY 1 DESC, 2 DESC, 3""")
        results["anomaly_checks"] = {
            "flash_sale_2025_07_15_detected": bool(db.execute(text(
                "SELECT COUNT(*) FROM anomaly WHERE domain='sales' AND anomaly_date='2025-07-15'")).scalar()),
            "west_marketing_2025_08_detected": bool(db.execute(text(
                "SELECT COUNT(*) FROM anomaly WHERE entity='West / Marketing' AND anomaly_date='2025-08-01'")).scalar()),
            "pricing_errors_detected": db.execute(text(
                "SELECT COUNT(*) FROM anomaly WHERE metric='Unit price vs list price' AND observed_value < 0.5 * expected_value")).scalar(),
            "injected_write_offs_detected": db.execute(text(
                "SELECT COUNT(*) FROM anomaly a WHERE a.domain='inventory' AND a.entity LIKE ANY (SELECT '%(' || i.movement_id || ')'"
                " FROM fact_inventory i WHERE i.movement_type='ADJUSTMENT' AND i.quantity <= -60)")).scalar(),
        }

        # 6. reporting: warehouse vs spreadsheet-style baseline (same report: revenue by month x region, 2025)
        f = FilterParams(start_date=date(2025, 1, 1), end_date=date(2025, 12, 31))
        wh_times, base_times = [], []
        for _ in range(args.runs):
            _, t = timed(report_service.build_report, db, "sales_summary", f, ["month", "region"])
            wh_times.append(t)
        for _ in range(max(3, args.runs // 4)):
            _, t = timed(baseline_spreadsheet_report, args.raw)
            base_times.append(t)
        wh_rows = report_service.build_report(db, "sales_summary", f, ["month", "region"])
        base_df = baseline_spreadsheet_report(args.raw)
        wh_total = sum(r["Revenue"] for r in wh_rows)
        base_total = float(base_df.sum().sum())
        results["reporting"] = {
            "report": "Revenue by month x region, calendar 2025",
            "warehouse_median_ms": round(statistics.median(wh_times) * 1000, 1),
            "warehouse_p95_ms": round(pct(wh_times, 0.95) * 1000, 1),
            "baseline_median_ms": round(statistics.median(base_times) * 1000, 1),
            "speedup_x": round(statistics.median(base_times) / statistics.median(wh_times), 1),
            "warehouse_total_revenue": round(wh_total, 2), "baseline_total_revenue": round(base_total, 2),
            "totals_differ_pct": round(abs(wh_total - base_total) / wh_total * 100, 3),
        }

    # 5. API response times (in-process, includes auth, validation, SQL and JSON serialisation)
    q = "start_date=2025-01-01&end_date=2025-12-31"
    endpoints = [f"/executive/kpis?{q}", f"/executive/trend?{q}", f"/executive/regions?{q}", f"/executive/alerts?{q}",
                 f"/sales/breakdown?dimension=category&{q}", f"/sales/growth/monthly?{q}", f"/sales/products?{q}",
                 f"/customers/summary?{q}", f"/customers/retention?{q}", f"/customers/cohorts?{q}",
                 f"/inventory/summary?{q}", "/inventory/stock", "/forecast?scope_type=total&scope_value=All",
                 "/recommendations", "/anomalies", "/etl/quality"]
    api_rows = []
    with TestClient(app) as client:
        token = client.post("/api/v1/auth/login", data={"username": "measure@bizintel.local",
                                                        "password": "Measure@12345"}).json()["access_token"]
        h = {"Authorization": f"Bearer {token}"}
        for ep in endpoints:
            client.get(f"/api/v1{ep}", headers=h)  # warm-up
            times = []
            for _ in range(args.runs):
                t0 = time.perf_counter()
                r = client.get(f"/api/v1{ep}", headers=h)
                times.append((time.perf_counter() - t0) * 1000)
                assert r.status_code == 200, (ep, r.status_code)
            api_rows.append({"endpoint": ep.split("?")[0], "p50_ms": round(pct(times, 0.5), 1),
                             "p95_ms": round(pct(times, 0.95), 1), "max_ms": round(max(times), 1)})
    results["api_response_times"] = api_rows

    # 7b. coverage (produced by pytest --cov-report=json:../docs/metrics/coverage.json)
    cov_file = REPO / "docs" / "metrics" / "coverage.json"
    if cov_file.exists():
        cov = json.loads(cov_file.read_text())
        results["test_coverage"] = {"percent_covered": round(cov["totals"]["percent_covered"], 2),
                                    "statements": cov["totals"]["num_statements"],
                                    "source": "pytest-cov JSON report"}
    out_dir = REPO / "docs" / "metrics"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "impact_metrics.json").write_text(json.dumps(results, indent=2, default=str))
    write_markdown(results, REPO / "docs" / "IMPACT_REPORT.md")
    print(json.dumps({k: v for k, v in results.items() if k in ("etl", "reporting")}, indent=2, default=str)[:3000])


def write_markdown(r: dict, path: Path):
    etl, rep = r["etl"], r["reporting"]
    lines = [
        "# Project impact report (measured)",
        "",
        f"Generated by `backend/scripts/measure_impact.py` on {r['measured_at']} "
        f"(Python {r['environment']['python']}, {r['environment']['cpu_count']} CPU cores, {r['environment']['platform']}).",
        "All numbers below come from actually running the code on the **synthetic** dataset; re-run the script to "
        "reproduce them on your machine (absolute timings will differ with hardware).",
        "",
        "## 1. ETL volume, speed and data quality",
        "",
        "| Metric | Value |", "|---|---|",
        f"| Files processed | {etl['files']} |",
        f"| Source rows read | {etl['rows_read']:,} |",
        f"| Rows loaded into the warehouse | {etl['rows_loaded']:,} |",
        f"| Duplicate rows removed | {etl['duplicates_removed']:,} |",
        f"| Invalid rows rejected (kept for review) | {etl['rows_rejected']:,} |",
        f"| End-to-end ETL time (fresh database) | {etl['duration_seconds']:.1f} s |",
        f"| Throughput | {etl['rows_per_second']:,} rows/s |",
        f"| Analytics job (segmentation + 18 forecasts + anomalies + recommendations) | {r['analytics']['duration_seconds']:.1f} s |",
        "",
        "**Data quality before vs after cleaning** (validity = % of rows that pass every rule; *before* = as received "
        "with no cleaning, *after* = once cleaned and de-duplicated):",
        "",
        "| Dataset | Rows read | Duplicates removed | Rejected | Loaded | Validity before | Validity after | Completeness before -> after |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for d in etl["per_dataset"]:
        lines.append(f"| {d['dataset_type']} | {d['rows_read']:,} | {d['exact_duplicates_removed'] + d['key_duplicates_removed']:,} | "
                     f"{d['rows_rejected']:,} | {d['rows_loaded']:,} | {d['validity_before']:.2f}% | {d['validity_after']:.2f}% | "
                     f"{d['completeness_before']:.2f}% -> {d['completeness_after']:.2f}% |")
    lines += [
        "",
        "## 2. Reporting: automated warehouse vs spreadsheet-style baseline",
        "",
        f"Report: *{rep['report']}*. The **baseline** re-reads the raw CSV files and repeats the cleaning, joining and "
        "pivoting in pandas every time (a scripted stand-in for today's disconnected-spreadsheet process). It does "
        "**not** include any human effort, so the real-world gap is larger than shown.",
        "",
        "| Approach | Median time | p95 |", "|---|---:|---:|",
        f"| BizIntel warehouse (SQL on star schema) | {rep['warehouse_median_ms']} ms | {rep['warehouse_p95_ms']} ms |",
        f"| Baseline (re-process raw files) | {rep['baseline_median_ms']} ms | - |",
        "",
        f"Measured speed-up: **{rep['speedup_x']}x**. Correctness check - total 2025 revenue: warehouse "
        f"₹{rep['warehouse_total_revenue']:,.0f} vs baseline ₹{rep['baseline_total_revenue']:,.0f} "
        f"(difference {rep['totals_differ_pct']}%).",
        "",
        "## 3. API response times",
        "",
        "In-process measurements (FastAPI TestClient, includes JWT auth, validation, SQL and JSON serialisation; "
        "excludes network).",
        "",
        "| Endpoint | p50 | p95 | max |", "|---|---:|---:|---:|",
    ]
    for a in r["api_response_times"]:
        lines.append(f"| `{a['endpoint']}` | {a['p50_ms']} ms | {a['p95_ms']} ms | {a['max_ms']} ms |")
    lines += [
        "",
        "## 4. Forecast accuracy (chronological hold-out: last 16 complete weeks)",
        "",
        "MAE/RMSE are per week (₹ for sales, units for demand). MAPE is shown because no weekly actual is near zero. "
        "Positive improvement = selected model beat the seasonal-naive baseline on the hold-out.",
        "",
        "| Series | Selected model | MAE | MAPE | Baseline MAPE | MAE improvement vs baseline |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for f in r["forecast_accuracy"]:
        lines.append(f"| {f['forecast_type']} / {f['scope_type']} / {f['scope_value']} | {f['model_name']} | {f['mae']:,} | "
                     f"{f['mape'] if f['mape'] is not None else 'n/a'}% | {f['baseline_mape'] if f['baseline_mape'] is not None else 'n/a'}% | "
                     f"{f['mae_improvement_pct']}% |")
    ac = r["anomaly_checks"]
    lines += [
        "",
        "## 5. Anomaly detection against known injected events",
        "",
        "| Injected event (from the generator manifest) | Detected? |", "|---|---|",
        f"| Flash-sale spike on 2025-07-15 | {'Yes' if ac['flash_sale_2025_07_15_detected'] else 'No'} |",
        f"| West marketing-expense spike, Aug 2025 | {'Yes' if ac['west_marketing_2025_08_detected'] else 'No'} |",
        f"| Large inventory write-offs (3 injected) | {ac['injected_write_offs_detected']} of 3 |",
        f"| Pricing errors (15 injected at 10 % of list; ~1 falls on a row later rejected by the ETL) | "
        f"{ac['pricing_errors_detected']} flagged |",
        "",
    ]
    if "test_coverage" in r:
        tc = r["test_coverage"]
        lines += ["## 6. Automated test coverage", "",
                  f"Line coverage of `backend/app`: **{tc['percent_covered']}%** of {tc['statements']:,} statements "
                  "(pytest-cov).", ""]
    lines += ["## What these numbers do *not* show", "",
              "- They are measured on synthetic data on one machine; they are not client results.",
              "- The reporting baseline excludes manual effort (copy/paste, emailing files, reconciling versions).",
              "- Forecast accuracy is for one hold-out window; a different period may score differently.",
              "- The model is *selected* on that same hold-out, so the selected model's score is slightly optimistic "
              "(see docs/ML_EVALUATION.md).", ""]
    path.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
