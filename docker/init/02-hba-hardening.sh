#!/bin/bash
set -e

# Hardening pg_hba.conf to strictly restrict saas_tenant_net to /^usr_ roles only
PG_HBA="${PGDATA:-/var/lib/postgresql/data}/pg_hba.conf"
TENANT_SUBNET="${TENANT_SUBNET:-172.21.0.0/16}"

is_hardening_in_valid_position() {
    local marker_line catchall_line
    marker_line=$(grep -n "BEGIN_SAAS_TENANT_NET_HARDENING" "$PG_HBA" 2>/dev/null | head -n 1 | cut -d: -f1)
    if [ -z "$marker_line" ]; then
        return 1
    fi
    # Check if a broader catch-all rule exists
    catchall_line=$(grep -nE "^\s*host\s+all\s+all\s+(all|0\.0\.0\.0/0)" "$PG_HBA" 2>/dev/null | head -n 1 | cut -d: -f1)
    if [ -n "$catchall_line" ]; then
        if [ "$marker_line" -ge "$catchall_line" ]; then
            return 1 # Hardening block is below catch-all -> unreachable!
        fi
    fi
    return 0
}

if [ -f "$PG_HBA" ]; then
    # Ensure template1 is permanently locked down from connections
    if pg_isready -q; then
        psql -U "${POSTGRES_USER:-postgres}" -d "${POSTGRES_DB:-postgres}" -c "REVOKE CONNECT ON DATABASE template1 FROM PUBLIC;" 2>/dev/null || true
        psql -U "${POSTGRES_USER:-postgres}" -d "${POSTGRES_DB:-postgres}" -c "ALTER DATABASE template1 WITH ALLOW_CONNECTIONS false;" 2>/dev/null || true
    fi

    # Fast path: check if the exact hardening block with current subnet is active AND strictly before catch-all
    if grep -q "BEGIN_SAAS_TENANT_NET_HARDENING" "$PG_HBA" && grep -q "$TENANT_SUBNET" "$PG_HBA"; then
        if is_hardening_in_valid_position; then
            exit 0
        fi
    fi

    echo "Configuring saas_tenant_net ($TENANT_SUBNET) pg_hba allowlist rules in $PG_HBA..."
    
    # Remove any existing hardening block or old manual lines idempotently
    sed -i '/# BEGIN_SAAS_TENANT_NET_HARDENING/,/# END_SAAS_TENANT_NET_HARDENING/d' "$PG_HBA"
    sed -i '/# SaaS Tenant Subnet Isolation/d' "$PG_HBA"
    sed -i '/host all postgres/d' "$PG_HBA"
    sed -i '/host all odoo/d' "$PG_HBA"

    # Prepare the allowlist rules
    RULES="# BEGIN_SAAS_TENANT_NET_HARDENING\n# SaaS Tenant Subnet Isolation (saas_tenant_net)\nhost all /^usr_ ${TENANT_SUBNET} scram-sha-256\nhost all all ${TENANT_SUBNET} reject\n# END_SAAS_TENANT_NET_HARDENING\n"
    
    # Insert before the first 'host all all all' generic line if present, else prepend at line 1 (fail-closed, never append to EOF)
    if grep -qE "^\s*host\s+all\s+all\s+(all|0\.0\.0\.0/0)" "$PG_HBA"; then
        sed -i "/^\s*host\s\+all\s\+all\s\+\(all\|0\.0\.0\.0\/0\)/i $RULES" "$PG_HBA"
    else
        sed -i "1i $RULES" "$PG_HBA"
    fi

    # Fail closed loudly if the block did not land in valid position
    if ! is_hardening_in_valid_position; then
        echo "ERROR: Failed to apply SaaS Tenant Net hardening block in valid position in $PG_HBA" >&2
        exit 1
    fi

    # Reload config and harden template1 if postgres is currently running
    if pg_isready -q; then
        psql -U "${POSTGRES_USER:-postgres}" -d "${POSTGRES_DB:-postgres}" -c "SELECT pg_reload_conf();" || true
        psql -U "${POSTGRES_USER:-postgres}" -d "${POSTGRES_DB:-postgres}" -c "REVOKE CONNECT ON DATABASE template1 FROM PUBLIC;" || true
        echo "PostgreSQL configuration reloaded and template1 hardened successfully."
    fi
fi
