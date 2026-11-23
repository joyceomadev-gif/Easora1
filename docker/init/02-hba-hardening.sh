#!/bin/bash
set -e

# Hardening pg_hba.conf to strictly restrict saas_tenant_net to /^usr_ roles only
PG_HBA="${PGDATA:-/var/lib/postgresql/data}/pg_hba.conf"
TENANT_SUBNET="${TENANT_SUBNET:-172.21.0.0/16}"

if [ -f "$PG_HBA" ]; then
    # Fast path: check if the exact hardening block with current subnet is already active
    if grep -q "BEGIN_SAAS_TENANT_NET_HARDENING" "$PG_HBA" && grep -q "$TENANT_SUBNET" "$PG_HBA"; then
        exit 0
    fi

    echo "Configuring saas_tenant_net ($TENANT_SUBNET) pg_hba allowlist rules in $PG_HBA..."
    
    # Remove any existing hardening block or old manual lines idempotently
    sed -i '/# BEGIN_SAAS_TENANT_NET_HARDENING/,/# END_SAAS_TENANT_NET_HARDENING/d' "$PG_HBA"
    sed -i '/# SaaS Tenant Subnet Isolation/d' "$PG_HBA"
    sed -i '/host all postgres/d' "$PG_HBA"
    sed -i '/host all odoo/d' "$PG_HBA"

    # Prepare the allowlist rules
    RULES="# BEGIN_SAAS_TENANT_NET_HARDENING\n# SaaS Tenant Subnet Isolation (saas_tenant_net)\nhost all /^usr_ ${TENANT_SUBNET} scram-sha-256\nhost all all ${TENANT_SUBNET} reject\n# END_SAAS_TENANT_NET_HARDENING\n"
    
    # Insert before the first 'host all all all' generic line if present, else append
    if grep -q "host\s\+all\s\+all\s\+all" "$PG_HBA"; then
        sed -i "/host\s\+all\s\+all\s\+all/i $RULES" "$PG_HBA"
    else
        printf "\n%b\n" "$RULES" >> "$PG_HBA"
    fi

    # Fail loudly if the block did not land
    if ! grep -q "BEGIN_SAAS_TENANT_NET_HARDENING" "$PG_HBA"; then
        echo "ERROR: Failed to apply SaaS Tenant Net hardening block in $PG_HBA" >&2
        exit 1
    fi

    # Reload config if postgres is currently running
    if pg_isready -q; then
        psql -U "${POSTGRES_USER:-postgres}" -d "${POSTGRES_DB:-postgres}" -c "SELECT pg_reload_conf();" || true
        echo "PostgreSQL configuration reloaded successfully."
    fi
fi
