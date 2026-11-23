#!/bin/bash
set -e

ODOO_PASS="${DB_PASSWORD:-${POSTGRES_PASSWORD:-odoo}}"

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<SQL
DO \$\$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'odoo') THEN
        CREATE ROLE odoo WITH LOGIN CREATEDB NOSUPERUSER PASSWORD '$ODOO_PASS';
    ELSE
        ALTER ROLE odoo WITH PASSWORD '$ODOO_PASS';
    END IF;
END
\$\$;
SQL
