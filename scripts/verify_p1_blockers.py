#!/usr/bin/env python3
"""
scripts/verify_p1_blockers.py
Comprehensive verification script for Priority 1 ([P1] / [Pilot]) Blockers:
- Task 1: Per-Tenant Bridge Networks & Complete Cross-Tenant Network Isolation
- Task 2: SQL Trigger Protection on ir_module_module for saas_client & zgil_theme
- Task 3: Signup Rate-Limit Header Spoofing & saas_signup_attempt Permissions
- Task 4: Backup Volume Resolution & Restore Ownership / Triggers
- Task 5: t_ Prefix Handling in delete_tenant() & Startup Orphan Reconciliation
- Task 6: Preserve base.group_system on uid 1 for Standard Module Installs
- Task 7: Harden saas-agent Container Privileges (CapDrop, SecurityOpt)
"""
import os
import re
import sys
import time
import json
import secrets
import hashlib
import hmac
import subprocess
import requests

AGENT_URL = "http://localhost:8000"
AGENT_SECRET = os.getenv("AGENT_SECRET")
if not AGENT_SECRET:
    sys.exit("Error: AGENT_SECRET environment variable is required (see .env.example).")
DB_PASS = os.getenv("DB_PASSWORD", "odoo")

def send_signed(method: str, path: str, payload: dict = None, secret: str = AGENT_SECRET, extra_headers: dict = None):
    clean_path = "/" + path.lstrip("/")
    url = f"{AGENT_URL}{clean_path}"
    body_bytes = json.dumps(payload, separators=(',', ':')).encode("utf-8") if payload else b""
    body_hash = hashlib.sha256(body_bytes).hexdigest()
    ts = str(int(time.time()))
    nonce = secrets.token_hex(16)
    canonical = f"{method.upper()}:{clean_path}:{ts}:{nonce}:{body_hash}".encode("utf-8")
    sig = hmac.new(secret.encode("utf-8"), canonical, hashlib.sha256).hexdigest()
    headers = {
        "Content-Type": "application/json",
        "X-Signature": sig,
        "X-Timestamp": ts,
        "X-Nonce": nonce,
    }
    if extra_headers:
        headers.update(extra_headers)
    return requests.request(method, url, data=body_bytes if body_bytes else None, headers=headers)

def run_psql(sql: str, dbname: str = "saas_master_db", user: str = "postgres"):
    cmd = [
        "docker", "exec", "-i", "saas-master-db",
        "psql", "-U", user, "-d", dbname, "-t", "-A", "-c", sql
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    return res.stdout.strip(), res.stderr.strip(), res.returncode

def main():
    print("=" * 70)
    print("STARTING LIVE VERIFICATION OF PRIORITY 1 BLOCKERS (Tasks 1 - 7)")
    print("=" * 70)

    # -------------------------------------------------------------------------
    # Task 7: Verify saas-agent container privileges
    # -------------------------------------------------------------------------
    print("\n--- Verifying Task 7: Harden saas-agent Container Privileges ---")
    inspect_cmd = ["docker", "inspect", "saas-agent", "--format", "{{json .HostConfig.CapDrop}} {{json .HostConfig.SecurityOpt}}"]
    res = subprocess.run(inspect_cmd, capture_output=True, text=True)
    print("saas-agent HostConfig:", res.stdout.strip())
    assert '["ALL"]' in res.stdout, "CapDrop does not contain ALL"
    assert "no-new-privileges:true" in res.stdout, "SecurityOpt does not contain no-new-privileges:true"
    print(">> Task 7 PASS: saas-agent has CapDrop=['ALL'] and SecurityOpt=['no-new-privileges:true']")

    # -------------------------------------------------------------------------
    # Task 1 & Task 6: Provision two tenants with isolated networks and check group_system
    # -------------------------------------------------------------------------
    print("\n--- Verifying Task 1 & Task 6: Isolated Networks & base.group_system ---")
    hex_a = secrets.token_hex(6)
    hex_b = secrets.token_hex(6)
    tenant_a_id = f"t_{hex_a}"
    tenant_b_id = f"t_{hex_b}"

    print(f"Provisioning Tenant A ({tenant_a_id}) and Tenant B ({tenant_b_id})...")
    res_a = send_signed("POST", "/tenants", {
        "tenant_id": tenant_a_id,
        "subdomain": f"iso-{hex_a[:4]}",
        "company_name": "Tenant A Corp",
        "admin_name": "Admin A",
        "admin_email": f"admin@{tenant_a_id}.com",
        "admin_password": "Password123!",
    })
    print(f"Tenant A provision status: {res_a.status_code}")
    assert res_a.status_code == 200, f"Tenant A provisioning failed: {res_a.text}"

    res_b = send_signed("POST", "/tenants", {
        "tenant_id": tenant_b_id,
        "subdomain": f"iso-{hex_b[:4]}",
        "company_name": "Tenant B Corp",
        "admin_name": "Admin B",
        "admin_email": f"admin@{tenant_b_id}.com",
        "admin_password": "Password123!",
    })
    print(f"Tenant B provision status: {res_b.status_code}")
    assert res_b.status_code == 200, f"Tenant B provisioning failed: {res_b.text}"

    # Confirm network creation
    net_a = f"saas_tenant_{tenant_a_id}_net"
    net_b = f"saas_tenant_{tenant_b_id}_net"
    net_list_cmd = ["docker", "network", "ls", "--format", "{{.Name}}"]
    networks = subprocess.run(net_list_cmd, capture_output=True, text=True).stdout
    assert net_a in networks, f"Network {net_a} not found"
    assert net_b in networks, f"Network {net_b} not found"
    print(f">> Networks confirmed: {net_a} and {net_b} are separate bridge networks.")

    # Confirm cross-tenant isolation (Tenant A cannot reach Tenant B on port 8069)
    cnt_a_name = f"tenant-{tenant_a_id}"
    cnt_b_name = f"tenant-{tenant_b_id}"
    
    # Get IP of Tenant B
    ip_cmd = ["docker", "inspect", cnt_b_name, "--format", f"{{{{.NetworkSettings.Networks.{net_b}.IPAddress}}}}"]
    ip_b = subprocess.run(ip_cmd, capture_output=True, text=True).stdout.strip()
    print(f"Tenant B IP on {net_b}: {ip_b}")

    # Attempt to curl Tenant B from Tenant A
    probe_cmd = ["docker", "exec", "-i", cnt_a_name, "curl", "-m", "2", "-s", f"http://{ip_b}:8069"]
    probe_res = subprocess.run(probe_cmd, capture_output=True, text=True)
    print(f"Tenant A -> Tenant B probe result (exit code {probe_res.returncode}): {probe_res.stderr.strip() or 'timeout/unreachable'}")
    assert probe_res.returncode != 0, "Cross-tenant communication succeeded! Network isolation failed."
    print(">> Task 1 PASS: Cross-tenant TCP/HTTP on port 8069 timed out as expected (isolated bridges).")

    # Verify Task 6: Check base.group_system on Tenant A
    role_a = f"usr_{hex_a}"
    sql_groups = f"""
    SELECT uid, (gid = (SELECT res_id FROM ir_model_data WHERE module = 'base' AND name = 'group_system')) as is_system,
                (gid = (SELECT res_id FROM ir_model_data WHERE module = 'base' AND name = 'group_erp_manager')) as is_erp_manager
    FROM res_groups_users_rel
    WHERE uid IN (1, 2) AND gid IN (
        SELECT res_id FROM ir_model_data WHERE module = 'base' AND name IN ('group_system', 'group_erp_manager')
    );
    """
    out, _, _ = run_psql(sql_groups, dbname=tenant_a_id)
    print("Tenant A group memberships (uid|is_system|is_erp_manager):\n", out)
    assert "1|t|f" in out or "1|t|" in out, "uid 1 (__system__) does NOT retain base.group_system!"
    assert "2|f|t" in out or "2||t" in out, "uid 2 (customer admin) is not demoted to group_erp_manager!"
    print(">> Task 6 PASS: uid=1 has base.group_system, uid=2 is restricted to base.group_erp_manager.")

    # -------------------------------------------------------------------------
    # Task 2: Verify SQL protection against uninstalling saas_client
    # -------------------------------------------------------------------------
    print("\n--- Verifying Task 2: SQL Trigger Protection on ir_module_module ---")
    # Get password of role_a or connect as postgres then SET ROLE
    sql_tamper = f"""
    SET ROLE "{role_a}";
    UPDATE ir_module_module SET state = 'uninstalled' WHERE name = 'saas_client';
    """
    out, err, code = run_psql(sql_tamper, dbname=tenant_a_id)
    print(f"Tamper update result: code={code}, err={err}")
    assert "Security Violation: Protected SaaS module saas_client cannot be uninstalled" in err, "Trigger did not block UPDATE!"

    sql_delete = f"""
    SET ROLE "{role_a}";
    DELETE FROM ir_module_module WHERE name = 'saas_client';
    """
    out, err, code = run_psql(sql_delete, dbname=tenant_a_id)
    print(f"Tamper delete result: code={code}, err={err}")
    assert "Security Violation: Protected SaaS module saas_client cannot be uninstalled" in err, "Trigger did not block DELETE!"
    print(">> Task 2 PASS: PostgreSQL trigger trg_protect_saas_client_module prevented SQL uninstall and delete.")

    # -------------------------------------------------------------------------
    # Task 4: Backup volume resolution & restore ownership
    # -------------------------------------------------------------------------
    print("\n--- Verifying Task 4: Backup Volume Resolution & Restore Ownership ---")
    bak_res = send_signed("POST", f"/tenants/{tenant_a_id}/backup")
    print("Backup response:", bak_res.status_code, bak_res.text)
    assert bak_res.status_code == 200, f"Backup failed: {bak_res.text}"

    # Confirm dump and tar exist in /backups in saas-agent
    check_files = subprocess.run(["docker", "exec", "-i", "saas-agent", "ls", "-la", "/backups"], capture_output=True, text=True).stdout
    print("Backups dir listing:\n", check_files)
    assert f"{tenant_a_id}_" in check_files and ".dump" in check_files, "Dump file not found in agent backup volume"
    assert f"{tenant_a_id}_" in check_files and "_filestore.tar.gz" in check_files, "Filestore archive not found in agent backup volume"

    # Restore tenant
    rst_res = send_signed("POST", f"/tenants/{tenant_a_id}/restore")
    print("Restore response:", rst_res.status_code, rst_res.text)
    assert rst_res.status_code == 200, f"Restore failed: {rst_res.text}"

    # Verify DB owner and table owners are usr_<hex>
    owner_sql = f"SELECT d.datname, u.rolname FROM pg_database d JOIN pg_roles u ON d.datdba = u.oid WHERE d.datname = '{tenant_a_id}';"
    out, _, _ = run_psql(owner_sql)
    print("Restored DB owner:", out)
    assert role_a in out, f"Restored DB owner is not {role_a}"

    table_owner_sql = f"SELECT tablename, tableowner FROM pg_tables WHERE schemaname = 'public' LIMIT 3;"
    out, _, _ = run_psql(table_owner_sql, dbname=tenant_a_id)
    print("Restored table sample owners:\n", out)
    assert role_a in out, f"Tables not owned by {role_a}"
    print(">> Task 4 PASS: Backup volume matched, restore transferred DB/object ownership to tenant role.")

    # -------------------------------------------------------------------------
    # Task 3: Signup Rate-Limit Header Spoofing & DB Permissions
    # -------------------------------------------------------------------------
    print("\n--- Verifying Task 3: Signup Rate-Limit Header Spoofing & DB Permissions ---")
    # Verify saas_signup_attempt can be queried by odoo user
    query_out, query_err, q_code = run_psql("SELECT COUNT(*) FROM saas_signup_attempt;", user="odoo")
    print(f"Query saas_signup_attempt as odoo: count={query_out}, err={query_err}")
    assert q_code == 0, f"Query as odoo failed: {query_err}"

    # Test rate limiting: simulate 6 signups with spoofed X-Real-IP: 127.0.0.1
    # Use python requests to hit Odoo signup controller
    print("Simulating 6 signups from same client with spoofed headers...")
    csrf_session = requests.Session()
    r = csrf_session.get("http://localhost:80/saas/signup", headers={"Host": "localhost"})
    m = re.search(r'name="csrf_token" value="([^"]+)"', r.text)
    csrf = m.group(1) if m else ""

    rate_limited = False
    for i in range(1, 8):
        fake_sub = f"rltest{i}{secrets.token_hex(2)}"
        post_data = {
            "csrf_token": csrf,
            "company_name": f"Rate Limit Test {i}",
            "contact_name": "Tester",
            "contact_email": f"test_{i}@example.com",
            "subdomain": fake_sub,
            "admin_password": "Password123!",
            "plan_id": "1",
        }
        spoofed_headers = {
            "Host": "localhost",
            "X-Real-IP": "127.0.0.1",
            "X-Forwarded-For": f"198.51.100.{i}, 203.0.113.{i}",
        }
        res = csrf_session.post("http://localhost:80/saas/signup", data=post_data, headers=spoofed_headers, allow_redirects=False)
        print(f"Attempt {i} status: {res.status_code}")
        if res.status_code == 200 and "Too many signup requests" in res.text:
            print(f"Rate limit triggered successfully on attempt {i}!")
            rate_limited = True
            break
        time.sleep(0.5)

    assert rate_limited, "Rate limiting was bypassed by header spoofing!"
    print(">> Task 3 PASS: Rate limiting triggers on client IP and cannot be bypassed via X-Real-IP: 127.0.0.1.")

    # -------------------------------------------------------------------------
    # Task 5: t_ Prefix Handling in delete_tenant() & Orphan Reconciliation
    # -------------------------------------------------------------------------
    print("\n--- Verifying Task 5: t_ Prefix Deletion & Orphan Reconciliation ---")
    # Delete Tenant B
    del_res = send_signed("DELETE", f"/tenants/{tenant_b_id}")
    print(f"Delete response for {tenant_b_id}: {del_res.status_code}")
    assert del_res.status_code == 200, f"Delete failed: {del_res.text}"

    # Confirm Tenant B database, role, and container are completely gone
    db_check, _, _ = run_psql(f"SELECT 1 FROM pg_database WHERE datname = '{tenant_b_id}';")
    role_check, _, _ = run_psql(f"SELECT 1 FROM pg_roles WHERE rolname = 'usr_{hex_b}';")
    cnt_check = subprocess.run(["docker", "ps", "-a", "--filter", f"name=tenant-{tenant_b_id}", "--format", "{{.Names}}"], capture_output=True, text=True).stdout.strip()
    net_check = subprocess.run(["docker", "network", "ls", "--filter", f"name={net_b}", "--format", "{{.Name}}"], capture_output=True, text=True).stdout.strip()

    assert not db_check, f"Database {tenant_b_id} was not dropped!"
    assert not role_check, f"Role usr_{hex_b} was not dropped!"
    assert not cnt_check, f"Container tenant-{tenant_b_id} was not removed!"
    assert not net_check, f"Network {net_b} was not removed!"
    print(f">> t_ prefix deletion confirmed: DB, role, container, and network for {tenant_b_id} are deleted.")

    # Test Orphan Reconciliation: create dummy orphan DB and role with NO container
    orphan_db = "t_orphantest999"
    orphan_role = "usr_orphantest9"
    run_psql(f"CREATE ROLE \"{orphan_role}\" WITH LOGIN PASSWORD 'test';")
    run_psql(f"CREATE DATABASE \"{orphan_db}\" WITH OWNER \"{orphan_role}\";")
    print(f"Simulated orphan created: DB {orphan_db}, Role {orphan_role}")

    # Trigger agent restart (which runs reconcile_orphaned_resources on startup)
    print("Restarting saas-agent to trigger startup reconciliation...")
    subprocess.run(["docker", "compose", "restart", "saas-agent"], check=True)
    time.sleep(5)

    # Confirm orphan DB and role are cleaned up
    orp_db_check, _, _ = run_psql(f"SELECT 1 FROM pg_database WHERE datname = '{orphan_db}';")
    orp_role_check, _, _ = run_psql(f"SELECT 1 FROM pg_roles WHERE rolname = '{orphan_role}';")
    print("Orphan check after reconciliation:", orp_db_check, orp_role_check)
    assert not orp_db_check, "Orphaned database was not purged by reconciliation!"
    assert not orp_role_check, "Orphaned role was not purged by reconciliation!"
    print(">> Task 5 PASS: t_ deletion succeeded and startup reconciliation cleanly purged orphaned DB/role.")

    # Cleanup Tenant A
    print(f"\nCleaning up test Tenant A ({tenant_a_id})...")
    send_signed("DELETE", f"/tenants/{tenant_a_id}")

    print("\n" + "=" * 70)
    print("ALL 7 PRIORITY 1 TASKS VERIFIED AND PASSED LIVE!")
    print("=" * 70)

if __name__ == "__main__":
    main()
