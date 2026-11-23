#!/usr/bin/env python3
"""
Seed Template Database: odoo_template_base
Initializes and connection-locks the baseline template database for instant tenant cloning.
Works either via host python (reading .env) or via Docker CLI.
"""
import os
import subprocess

# Parse .env if present without needing external packages
env_file = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env")
env_vars = {}
if os.path.exists(env_file):
    with open(env_file, "r") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env_vars[k.strip()] = v.strip()

DB_PASSWORD = os.getenv("DB_PASSWORD") or env_vars.get("DB_PASSWORD", "odoo")
TEMPLATE_DB = "odoo_template_base"

def run_cmd(cmd):
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if result.returncode != 0 and "already exists" not in result.stderr:
        print(f"Warning/Error: {result.stderr.strip()}")
    return result

def init_template_db():
    print(f"1. Creating template database '{TEMPLATE_DB}' in PostgreSQL...")
    run_cmd(f'docker compose exec -T db psql -U postgres -d postgres -c "CREATE DATABASE \\"{TEMPLATE_DB}\\" OWNER odoo;"')
    run_cmd(f'docker compose exec -T db psql -U postgres -d postgres -c "ALTER DATABASE \\"{TEMPLATE_DB}\\" WITH ALLOW_CONNECTIONS = true;"')

    print(f"2. Installing base modules (base, web, zgil_theme, saas_client) on '{TEMPLATE_DB}'...")
    cmd = (
        f'docker compose exec -T master-odoo odoo -d {TEMPLATE_DB} '
        f'-i base,web,zgil_theme,saas_client --stop-after-init'
    )
    result = run_cmd(cmd)
    if result.returncode == 0:
        print("   Base modules installed successfully.")

    print(f"3. Locking connections on '{TEMPLATE_DB}' for safe template cloning...")
    run_cmd(f'docker compose exec -T db psql -U postgres -d postgres -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = \'{TEMPLATE_DB}\' AND pid <> pg_backend_pid();"')
    run_cmd(f'docker compose exec -T db psql -U postgres -d postgres -c "ALTER DATABASE \\"{TEMPLATE_DB}\\" WITH ALLOW_CONNECTIONS = false;"')
    print("Template initialization complete! Database is connection-locked and ready for instant cloning.")

if __name__ == "__main__":
    init_template_db()
