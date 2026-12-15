# 13 · Limitations and future enhancements

## Limitations (stated honestly)
* **Synthetic data.** Patterns were generated, some deliberately planted; results say nothing about a real retailer.
* **Docker Compose was not executed in the build environment** (no access to Docker Hub). The images,
  compose file and entrypoint were written and syntax-checked (`docker compose config`), and the exact
  entrypoint steps (migrate → seed → serve) were run natively against PostgreSQL 16. Run `docker compose up --build`
  on your machine to confirm.
* **No `.pbix` file.** The Power BI layer (views, read-only role, DAX, guide) is provided, but a report was
  not built or verified in Power BI Desktop; DAX measures are documented, not tested.
* **Postman collection** is generated from the OpenAPI schema; the API itself is tested with pytest, not with Postman runs.
* **Forecasting**: single hold-out window; model chosen on the same window it is scored on (slightly optimistic);
  no holiday calendar; weekly revenue is heavy-tailed so intervals are wide.
* **Inventory** is modelled for one central warehouse; no per-store stock, no open purchase orders.
* **CLV** is a simple historical formula, not a probabilistic model (e.g. BG/NBD + Gamma-Gamma).
* **Dimensions are SCD type 1** – historical attribute changes are overwritten.
* **Security** is suitable for a local demo: no HTTPS termination, refresh tokens, rate limiting, account
  lock-out or audit trail; JWT stored in `localStorage` (an httpOnly cookie would resist XSS better).
* **Background jobs** run in-process (FastAPI BackgroundTasks / APScheduler) – fine for one instance, not for a cluster.
* The frontend has no automated UI tests (it is checked by build + manual review + screenshots).

## Future enhancements
| Area | Enhancement |
|---|---|
| Forecasting | rolling-origin back-testing, separate validation window, Prophet/SARIMA/gradient boosting with holiday features, hierarchical reconciliation (total = Σ regions) |
| Customers | probabilistic CLV (lifetimes library), churn prediction model, next-best-offer |
| Inventory | multi-warehouse stock, open POs, safety stock from demand variability, EOQ |
| Data | SCD type 2 dimensions, data contracts, Great Expectations-style suites, CDC from source systems, object storage for uploads |
| Platform | Celery/RQ workers, Redis cache for heavy queries, materialised views refreshed after ETL, OpenTelemetry tracing |
| Security | HTTPS, refresh tokens in httpOnly cookies, rate limiting, audit log, SSO (OAuth2/OIDC), row-level security per region manager |
| Frontend | Playwright end-to-end tests, dark mode, saved views, scheduled e-mail reports |
| BI | published Power BI report with incremental refresh, semantic model documentation |
| Deployment | Kubernetes/Helm or a managed container service, IaC (Terraform), blue-green deploys |
