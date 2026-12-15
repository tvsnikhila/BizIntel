# Power BI integration

BizIntel ships a **Power BI-ready reporting layer** inside PostgreSQL. Power BI reads the same
views the React dashboard and API use, so numbers match across tools.

> **Honesty note:** this repository does **not** contain a `.pbix` file. Power BI Desktop is a
> Windows desktop application and no report file was built or verified as part of this project.
> Everything needed to build one in about 30 minutes is below: the views, a read-only login,
> the star-schema relationships, documented DAX measures and a suggested page layout.

| File | Purpose |
|---|---|
| [`CONNECTING_POWER_BI.md`](CONNECTING_POWER_BI.md) | Step-by-step: connect Power BI Desktop to PostgreSQL, load the model, set relationships |
| [`DAX_MEASURES.md`](DAX_MEASURES.md) | All measures (revenue, profit margin, growth, retention, inventory turnover, ...) with definitions |
| [`reporting_queries.sql`](reporting_queries.sql) | Analytical SQL (CTEs + window functions) you can paste into Power BI's *Advanced options → SQL statement* or run in psql |
| `../backend/app/sql/reporting_views.sql` | The views themselves (created by Alembic migration `0002`) |

The React dashboard remains fully functional without Power BI.
