#!/bin/bash
set -e

ODOO_PASS="${DB_PASSWORD:?DB_PASSWORD or POSTGRES_PASSWORD must be set}"

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<SQL
ALTER SYSTEM SET max_connections = 250;
DO \$\$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'odoo') THEN
        CREATE ROLE odoo WITH LOGIN NOCREATEDB NOSUPERUSER PASSWORD '$ODOO_PASS';
    ELSE
        ALTER ROLE odoo WITH NOCREATEDB PASSWORD '$ODOO_PASS';
    END IF;
END
\$\$;
SQL
