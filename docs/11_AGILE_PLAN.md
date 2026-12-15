# 11 · Agile delivery plan (SDLC)

The build followed the 9 phases requested, organised as 5 two-week sprints (Scrum-style). In practice
the phases were executed and tested in order, each one verified before the next.

| Sprint | Phases | Sprint goal | Key deliverables | Done when |
|---|---|---|---|---|
| 1 | 1–2 | Foundations | BRD/FRD draft, architecture, repo structure, synthetic data generator, star schema + migrations, reporting views | migrations apply on an empty DB; generator reproducible by seed |
| 2 | 3 | Trusted data | ETL (extract, clean, validate, load), quality metrics, rejected rows, logs, incremental load, CLI & scheduler | full dataset loads; every row accounted for; re-run is a no-op |
| 3 | 4, 6 | Insight engine | FastAPI layered backend, analytics endpoints with filters & pagination, forecasting, RFM/K-Means, anomaly detection | endpoints return correct numbers (reconciled), models evaluated without leakage |
| 4 | 5, 7 | User value | React dashboards (8 pages), drill-down, recommendations, report builder & exports | each user story's acceptance criteria demonstrably met |
| 5 | 8–9 | Production readiness | JWT + RBAC, 158 tests & CI, Docker Compose, Power BI layer, docs, measured impact, screenshots | CI green, coverage ≥ 85 %, docs complete, numbers measured |

## Backlog (epics → stories)
| Epic | Stories |
|---|---|
| E1 Data foundation | US-09, US-10, US-11 |
| E2 Executive insight | US-01, US-02, US-03 |
| E3 Analytics | US-04, US-05, US-06, US-13, US-14 |
| E4 Predictive | US-07 |
| E5 Reporting & BI | US-08, US-15 |
| E6 Security & admin | US-12 |

## Definition of Done
Code reviewed against lint rules · unit/integration tests added and passing · acceptance criteria demonstrated ·
API documented in Swagger · no hard-coded secrets · docs updated · PROJECT_STATUS.md ticked.

## Ceremonies (as would be run in a team)
Sprint planning (prioritise backlog by business value), daily stand-up, sprint review demo to stakeholders
(manager + analyst personas), retrospective. Example retro item from this build: *"Isolation Forest alone
missed clustered pricing errors → add pattern-specific detectors and a test for each planted story."*

## Risks & mitigations
| Risk | Mitigation |
|---|---|
| Messy source data breaks loads | per-file savepoints, clear error messages, rejected-row store |
| Over-claiming model accuracy | baseline comparison, chronological split, leakage test, documented caveats |
| Scope creep | MVP first (ETL + KPIs + dashboard), advanced features after |
| Environment differences | Docker Compose, pinned dependencies, CI |
