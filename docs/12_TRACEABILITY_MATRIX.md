# 12 · Requirements traceability matrix

| Business req. | Functional req. | User story | Implementation | Test(s) |
|---|---|---|---|---|
| BR-01 consolidate data | FR-09, FR-24 | US-01 | `models/warehouse.py`, migrations `0001`/`0002` | `test_database.py::test_star_schema_tables_exist`, `test_foreign_keys_defined`, `test_reporting_views_query[*]` |
| BR-02 CSV & Excel | FR-02, FR-05 | US-09 | `etl/extract.py`, `POST /uploads` | `test_etl.py::test_every_dataset_loaded` (suppliers & expenses are .xlsx), `test_api.py::test_upload_and_etl_via_api` |
| BR-03 data quality handling | FR-04–FR-08 | US-10, US-11 | `etl/cleaning.py`, `etl/datasets.py` | `test_cleaning.py::*`, `test_etl.py::test_sales_duplicates_and_rejections_match_injected_problems`, `test_rejected_rows_are_stored_with_raw_values`, `test_measures_computed_correctly` |
| BR-04 no double load, incremental | FR-03, FR-09 | US-09 | `pipeline.register_file` (SHA-256), `load.load_records` | `test_etl.py::test_same_file_cannot_be_ingested_twice`, `test_incremental_load_skips_existing_rows`, `test_api.py::test_upload_and_etl_via_api` (409), `test_database.py::test_unique_transaction_id` |
| BR-05 quality metrics, logs, clear failures | FR-10–FR-12 | US-10, US-11 | `etl_run`, `etl_file_result`, `etl_log`, advisory lock, `GET /etl/*` | `test_etl.py::test_file_missing_columns_fails_with_clear_message`, `test_failed_file_does_not_block_other_files`, `test_runs_are_logged` |
| BR-06 executive KPIs & alerts | FR-13 | US-01, US-02 | `kpi_service.py`, `kpi_calculations.py`, Executive page | `test_kpi_calculations.py::*`, `test_business_metrics.py::test_kpis_match_independent_calculation`, `test_region_totals_reconcile_to_company_total` |
| BR-07 sales analysis & drill-down | FR-14, FR-21 | US-04, US-05 | `sales_repository.py`, Sales page | `test_api.py::test_filters_narrow_results`, `test_drilldown_category_to_subcategory`, `test_pagination`, `test_business_metrics.py::test_monthly_growth_matches_manual` |
| BR-08 customer analysis | FR-15 | US-06 | `customer_repository.py`, `ml/segmentation.py` | `test_ml.py::test_rfm_scores_and_segments`, `test_clv_uses_churn_lifespan`, `test_business_metrics.py::test_repeat_purchase_rate` |
| BR-09 inventory & operations | FR-16 | US-13, US-14 | `inventory_repository.py`, `vw_inventory_status` | `test_business_metrics.py::test_inventory_stock_equals_sum_of_movements`, `test_inventory_turnover_formula` |
| BR-10 forecasting | FR-17 | US-07 | `ml/forecasting.py`, `analytics_job.run_forecasting` | `test_ml.py::test_chronological_split_has_no_leakage`, `test_models_only_see_training_data`, `test_metrics_known_values`, `test_business_metrics.py::test_forecast_evaluation_stored_and_sane` |
| BR-11 anomalies | FR-18 | US-14 | `ml/anomalies.py` | `test_ml.py::test_daily_anomaly_detects_injected_spike`, `test_expense_anomaly_ignores_company_wide_seasonality`, `test_price_deviation_catches_clustered_pricing_errors` |
| BR-12 recommendations | FR-19 | US-03, US-13 | `recommendation_service.py` | `test_business_metrics.py::test_analytics_detected_injected_stories`, `test_api.py::test_recommendation_status_update` |
| BR-13 reports & export | FR-20 | US-08 | `report_service.py`, Reports page | `test_api.py::test_report_preview_and_exports`, `test_other_report_types[*]`, `test_bad_report_group_by` |
| BR-14 consistent filters | FR-21 | US-04 | `core/deps.get_filters`, `repositories/base.sales_filter`, `FilterContext.jsx` | `test_api.py::test_filters_narrow_results`, `test_multi_value_filters`, `test_invalid_inputs_return_422` |
| BR-15 role-based access | FR-22 | US-12 | `core/security.py`, `core/deps.require_roles`, `AuthContext.jsx` | `test_auth.py::*` (17 tests incl. role matrix) |
| BR-16 Power BI | FR-24 | US-15 | `powerbi/*`, `db/init/01_reporting_role.sh` | manual: queries executed; read-only role verified (see `10_TESTING.md`) |
| BR-17 measured impact | – | – | `scripts/measure_impact.py` → `IMPACT_REPORT.md` | reproducible script |
| BR-18 one-command, open source | – | – | `docker-compose.yml`, `.env.example` | CI `docker-build` job |
| NFR-08 test coverage | – | – | `.github/workflows/ci.yml` | coverage gate 85 % |
