#!/usr/bin/env bash
# Runs once when the PostgreSQL volume is first created.
# Creates a READ-ONLY role for Power BI / BI tools (least privilege).
set -e
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<SQL
DO \$\$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '${REPORTING_DB_USER:-bizintel_reporting}') THEN
    CREATE ROLE ${REPORTING_DB_USER:-bizintel_reporting} LOGIN PASSWORD '${REPORTING_DB_PASSWORD:-change-me-reporting}';
  END IF;
END
\$\$;
GRANT CONNECT ON DATABASE $POSTGRES_DB TO ${REPORTING_DB_USER:-bizintel_reporting};
GRANT USAGE ON SCHEMA public TO ${REPORTING_DB_USER:-bizintel_reporting};
-- tables/views created later by the application owner become readable automatically
ALTER DEFAULT PRIVILEGES FOR ROLE $POSTGRES_USER IN SCHEMA public
  GRANT SELECT ON TABLES TO ${REPORTING_DB_USER:-bizintel_reporting};
SQL
