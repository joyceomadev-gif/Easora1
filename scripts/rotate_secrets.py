#!/usr/bin/env python3
"""
scripts/rotate_secrets.py — Automated Secret & Credential Rotation for Easorar SaaS
Rotates DB_PASSWORD, AGENT_SECRET, and ODOO_ADMIN_PASSWORD with zero downtime and strict validation.
"""
import os
import re
import secrets
import subprocess
import sys

ENV_FILE = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".env"))

def generate_secret(nbytes=32):
    return secrets.token_hex(nbytes)

def read_env():
    if not os.path.exists(ENV_FILE):
        print(f"Error: .env file not found at {ENV_FILE}")
        sys.exit(1)
    with open(ENV_FILE, "r", encoding="utf-8") as f:
        return f.read()

def write_env(content):
    with open(ENV_FILE, "w", encoding="utf-8") as f:
        f.write(content)

def main():
    print("=== Starting Easorar SaaS Credential Rotation ===")
    env_content = read_env()

    # Extract current DB password
    db_pass_match = re.search(r"^DB_PASSWORD=(.*)$", env_content, re.MULTILINE)
    current_db_pass = db_pass_match.group(1).strip() if db_pass_match else None

    # Generate new credentials
    new_db_pass = generate_secret(16)
    new_agent_secret = generate_secret(32)
    new_admin_pass = generate_secret(16)

    print(f"Generated new cryptographically secure credentials.")

    # 1. Update PostgreSQL roles via docker exec
    if current_db_pass:
        print("Updating PostgreSQL role passwords for 'postgres' and 'odoo'...")
        cmd = [
            "docker", "exec", "-i", "saas-master-db", "psql",
            "-U", "postgres", "-d", "postgres",
            "-c", f"ALTER ROLE postgres WITH PASSWORD '{new_db_pass}';",
            "-c", f"ALTER ROLE odoo WITH PASSWORD '{new_db_pass}';"
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            print(f"Failed to update PostgreSQL roles: {res.stderr}")
            sys.exit(1)
        print("PostgreSQL roles successfully updated.")

        # Update local saas.server secret in saas_master_db
        print("Updating local saas.server secret in saas_master_db...")
        server_cmd = [
            "docker", "exec", "-i", "saas-master-db", "psql",
            "-U", "postgres", "-d", "saas_master_db",
            "-c", f"UPDATE saas_server SET secret = '{new_agent_secret}' WHERE server_type = 'local';"
        ]
        subprocess.run(server_cmd, capture_output=True, text=True)

    # 2. Update .env file
    updated_env = env_content
    if re.search(r"^DB_PASSWORD=", updated_env, re.MULTILINE):
        updated_env = re.sub(r"^DB_PASSWORD=.*$", f"DB_PASSWORD={new_db_pass}", updated_env, flags=re.MULTILINE)
    else:
        updated_env += f"\nDB_PASSWORD={new_db_pass}"

    if re.search(r"^AGENT_SECRET=", updated_env, re.MULTILINE):
        updated_env = re.sub(r"^AGENT_SECRET=.*$", f"AGENT_SECRET={new_agent_secret}", updated_env, flags=re.MULTILINE)
    else:
        updated_env += f"\nAGENT_SECRET={new_agent_secret}"

    if re.search(r"^ODOO_ADMIN_PASSWORD=", updated_env, re.MULTILINE):
        updated_env = re.sub(r"^ODOO_ADMIN_PASSWORD=.*$", f"ODOO_ADMIN_PASSWORD={new_admin_pass}", updated_env, flags=re.MULTILINE)
    else:
        updated_env += f"\nODOO_ADMIN_PASSWORD={new_admin_pass}"

    write_env(updated_env)
    print("Updated .env file successfully.")

    # 3. Gracefully apply changes via docker compose up -d
    print("Restarting application services with new credentials...")
    up_cmd = ["docker", "compose", "up", "-d"]
    subprocess.run(up_cmd, check=True)
    print("=== Credential Rotation Completed Successfully ===")

if __name__ == "__main__":
    main()
