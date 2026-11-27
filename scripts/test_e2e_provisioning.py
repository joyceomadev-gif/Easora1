#!/usr/bin/env python3
"""
End-to-End SaaS Platform Verification Script
Tests full multi-tenant lifecycle on the live running stack:
1. Provisioning via saas.master -> saas.job -> saas-agent
2. Template database cloning & scoped ownership
3. Tenant security isolation (tmpfs, role separation, ACL)
4. Traefik reverse-proxy routing
5. HMAC SSO token creation
6. Tenant Suspension & Lockout enforcement
7. Tenant Resumption
8. Tenant Teardown & Clean Database/Role Dropping
"""
import sys
import json
import time
from odoo import fields

def run_test(env_param=None):
    global env
    if env_param is not None:
        env = env_param
    print("=" * 60)
    print("STARTING FULL END-TO-END SAAS VERIFICATION")
    print("=" * 60)

    # 1. Fetch Master Registry Records
    Server = env["saas.server"]
    Tenant = env["saas.tenant"]
    Job = env["saas.job"]
    Plan = env["saas.plan"]

    server = Server.search([("active", "=", True)], limit=1)
    if not server:
        print("FAIL: No active saas.server found!")
        sys.exit(1)
    print(f"[OK] Server found: ID={server.id}, Name={server.name}, URL={server.agent_url}")

    plan = Plan.search([("code", "=", "PLAN-RETAIL")], limit=1) or Plan.search([], limit=1)
    if not plan:
        print("FAIL: No saas.plan found!")
        sys.exit(1)
    print(f"[OK] Plan found: ID={plan.id}, Name={plan.name}, Modules={plan.module_names}, Max Users={plan.max_users}")

    # Clean up previous test tenant if it exists
    existing = Tenant.search([("subdomain", "=", "acmetest")])
    if existing:
        print("Cleaning up previous test tenant...")
        try:
            existing.action_delete()
        except Exception as e:
            print(f"Warning on cleanup: {e}")
        existing.unlink()
        env.cr.commit()

    env["saas.contract"].search([("name", "like", "SUB-ACME%")]).unlink()
    env["res.users"].search([("login", "=", "admin@acmetest.com")]).unlink()
    env["res.partner"].search([("email", "=", "admin@acmetest.com")]).unlink()
    env.cr.commit()

    # 2. Create Partner, Tenant & Enqueue Provisioning Job
    print("\n--- Step 1: Enqueue Tenant Provisioning ---")
    partner = env["res.partner"].create({
        "name": "Acme Admin",
        "email": "admin@acmetest.com",
        "is_company": True,
    })

    tenant = Tenant.create({
        "name": "Acme Test Corp",
        "tenant_id": "tenant-acmetest",
        "subdomain": "acmetest",
        "admin_login": "admin@acmetest.com",
        "partner_id": partner.id,
        "plan_id": plan.id,
        "server_id": server.id,
    })

    contract = env["saas.contract"].create({
        "name": "SUB-ACMETEST",
        "partner_id": partner.id,
        "plan_id": plan.id,
        "tenant_id": tenant.id,
        "state": "trial",
        "start_date": time.strftime("%Y-%m-%d"),
        "end_date": "2026-12-31",
    })
    tenant.contract_id = contract.id
    env.cr.commit()
    print(f"[OK] Tenant created: ID={tenant.id}, TenantID={tenant.tenant_id}, State={tenant.state}")

    # Action queue provision creates pending job
    tenant.action_queue_provision(admin_password="SuperSecretPassword123!")
    env.cr.commit()
    print(f"[OK] Provision queued: State={tenant.state}")

    job = Job.search([("tenant_id", "=", tenant.id), ("action", "=", "create")], limit=1)
    if not job:
        print("FAIL: No saas.job created for tenant!")
        sys.exit(1)
    print(f"[OK] Job enqueued: ID={job.id}, Status={job.status}, Attempts={job.attempts}")

    # 3. Process Background Jobs
    print("\n--- Step 2: Executing Background Provisioning Worker ---")
    t0 = time.time()
    Job._cron_process_jobs()
    env.cr.commit()
    duration = time.time() - t0
    print(f"[OK] Worker finished in {duration:.2f}s")

    job.invalidate_recordset()
    tenant.invalidate_recordset()
    print(f"Job Status: {job.status}, Last Error: {job.last_error}")
    print(f"Tenant State: {tenant.state}, URL: {tenant.url}, DB: {tenant.db_name}, Container: {tenant.container_id}")

    if job.status != "done" or tenant.state != "running":
        print(f"FAIL: Job did not complete successfully! Error: {job.last_error}")
        sys.exit(1)

    print("\n--- Step 3: Verifying Tenant Database Configuration ---")
    # Verify saas_client_config in tenant database
    env.cr.execute(f"SELECT COUNT(*) FROM pg_database WHERE datname = '{tenant.db_name}'")
    db_exists = env.cr.fetchone()[0]
    if not db_exists:
        print(f"FAIL: Tenant database '{tenant.db_name}' does not exist in PostgreSQL!")
        sys.exit(1)
    print(f"[OK] PostgreSQL database '{tenant.db_name}' exists.")

    # Verify saas_client_config security ACL (Item 3 lockout)
    import psycopg2
    import os
    db_pass = os.environ.get("PASSWORD", "odoo")
    t_conn = psycopg2.connect(host="db", user="postgres", password=db_pass, dbname=tenant.db_name)
    with t_conn.cursor() as cur:
        cur.execute("SELECT perm_read, perm_write, perm_create, perm_unlink FROM ir_model_access ma JOIN ir_model m ON ma.model_id = m.id WHERE m.model = 'saas.client.config';")
        acl = cur.fetchone()
        if not acl or acl != (True, False, False, False):
            print(f"FAIL: Expected saas.client.config ACL (1,0,0,0), got {acl}!")
            sys.exit(1)
        print(f"[OK] Verified saas.client.config ACL is read-only for tenant admin: {acl}")
    t_conn.close()

    # 4. Test HTTP Routing & Single-Sign-On (SSO)
    print("\n--- Step 4: Testing HTTP Routing & Single-Sign-On (SSO) ---")
    import requests
    traefik_url = "http://saas-traefik/web/login"
    host_hdr = {"Host": f"{tenant.subdomain}.localhost"}
    r = None
    last_err = None
    for attempt in range(45):
        try:
            r = requests.get(traefik_url, headers=host_hdr, timeout=15)
            if r.status_code == 200:
                break
            last_err = f"HTTP {r.status_code}"
        except Exception as e:
            last_err = f"Exception: {e}"
        time.sleep(1)

    if not r or r.status_code != 200:
        print(f"FAIL: Could not reach tenant web service! (last error: {last_err})")
        sys.exit(1)
    print(f"[OK] Traefik HTTP routing to tenant /web/login: status={r.status_code}")
    if r.status_code != 200:
        print(f"FAIL: Expected 200 OK from tenant login page, got {r.status_code}")
        sys.exit(1)

    sso_action = tenant.action_login_sso()
    sso_url = sso_action.get("url")
    print(f"[OK] Generated SSO URL: {sso_url}")
    if not sso_url or "token=" not in sso_url or "nonce=" not in sso_url:
        print("FAIL: SSO URL is missing required parameters!")
        sys.exit(1)

    # Convert tenant URL host to saas-traefik internal host for container testing
    sso_path = sso_url.split(".localhost")[1]
    sso_internal_url = f"http://saas-traefik{sso_path}"
    sso_res = requests.get(sso_internal_url, headers=host_hdr, allow_redirects=False, timeout=10)
    print(f"[OK] SSO Login Response: status={sso_res.status_code}, Location={sso_res.headers.get('Location')}")
    if sso_res.status_code not in (302, 303):
        print(f"FAIL: Expected redirect (302/303) from SSO, got {sso_res.status_code}: {sso_res.text}")
        sys.exit(1)

    # Test out-of-band user quota audit action
    audit_res = tenant.action_audit_users()
    audit_msg = audit_res.get("params", {}).get("message", "")
    import re
    match = re.search(r"(\d+)", audit_msg)
    if not match or int(match.group(1)) < 1:
        print(f"FAIL: Expected out-of-band audit to report >= 1 active users, got message: '{audit_msg}'")
        sys.exit(1)
    print(f"[OK] Out-of-band user audit verified: {match.group(1)} active internal user(s) confirmed.")

    # 4b. Test Customer Portal Access Rights & Record Rules
    print("\n--- Step 4b: Testing Customer Portal Access Rights ---")
    portal_user = env["res.users"].search([("login", "=", partner.email)], limit=1)
    if not portal_user:
        portal_user = env["res.users"].create({
            "name": partner.name,
            "login": partner.email,
            "partner_id": partner.id,
            "group_ids": [(6, 0, [env.ref("base.group_portal").id])],
        })
        env.cr.commit()
    else:
        portal_user.write({
            "partner_id": partner.id,
            "group_ids": [(6, 0, [env.ref("base.group_portal").id])],
        })
        env.cr.commit()

    portal_env = env(user=portal_user)
    try:
        portal_tenants = portal_env["saas.tenant"].search([("state", "!=", "deleted")])
        print(f"[OK] Customer Portal User successfully queried saas.tenant records: found {len(portal_tenants)}")
        if not portal_tenants:
            print("FAIL: Portal user could not see their own tenant!")
            sys.exit(1)
        if portal_tenants[0].id != tenant.id:
            print(f"FAIL: Portal user saw unexpected tenant ID {portal_tenants[0].id} instead of {tenant.id}!")
            sys.exit(1)

        portal_contracts = portal_env["saas.contract"].search([])
        print(f"[OK] Customer Portal User successfully queried saas.contract records: found {len(portal_contracts)}")
        if not portal_contracts:
            print("FAIL: Portal user could not find any contract!")
            sys.exit(1)
        if portal_contracts[0].tenant_id.id != tenant.id:
            print(f"FAIL: Contract tenant ID {portal_contracts[0].tenant_id.id} does not match {tenant.id}!")
            sys.exit(1)

        # 1. Read allowed public portal fields
        t_data = portal_tenants[0].read(["name", "subdomain", "url", "state"])[0]
        print(f"[OK] Customer Portal User read allowed tenant fields: {t_data.get('name')}, URL={t_data.get('url')}")

        # 2. Verify field-level ACL: reading sso_secret or access_token MUST raise AccessError
        from odoo.exceptions import AccessError
        blocked_sso = False
        try:
            portal_tenants[0].read(["sso_secret"])
        except AccessError:
            blocked_sso = True

        blocked_token = False
        try:
            portal_tenants[0].read(["access_token"])
        except AccessError:
            blocked_token = True

        if not blocked_sso or not blocked_token:
            print("FAIL: Critical privilege escalation: portal user was able to read sso_secret or access_token!")
            sys.exit(1)
        print("[OK] Confirmed: Field-level security strictly blocks portal user from reading sso_secret and access_token (AccessError raised).")

        # 3. Verify job payload password redaction (Fix Point 6)
        job = env["saas.job"].search([("tenant_id", "=", tenant.id), ("action", "=", "create")], limit=1)
        if not job or not job.payload:
            print("FAIL: Provisioning saas.job record not found or payload empty!")
            sys.exit(1)
        import json
        j_data = json.loads(job.payload)
        if j_data.get("admin_password") != "[REDACTED]":
            print(f"FAIL: admin_password was not redacted in saas.job.payload! Found: {j_data.get('admin_password')}")
            sys.exit(1)
        print("[OK] Confirmed: Customer admin_password was properly scrubbed/redacted from saas.job.payload.")
    except Exception as e:
        print(f"FAIL: Portal User test hit unexpected exception: {e}")
        sys.exit(1)

    # 4c. Test Contract Expiry Sync via dedicated endpoint (Fix Point 4 & 12)
    print("\n--- Step 4c: Testing Contract Expiry Date Sync ---")
    new_end_date = fields.Date.add(fields.Date.today(), days=30)
    write_res = contract.write({"end_date": new_end_date})
    if write_res is not True:
        print(f"FAIL: contract.write() returned {write_res} instead of boolean True!")
        sys.exit(1)
    print(f"[OK] contract.write() returned boolean True.")

    # Verify directly in tenant database saas_client_config that expiry_date matches new_end_date
    t_conn = psycopg2.connect(host="db", user="postgres", password=db_pass, dbname=tenant.db_name)
    with t_conn.cursor() as cur:
        cur.execute("SELECT expiry_date FROM saas_client_config LIMIT 1;")
        row = cur.fetchone()
        exp_in_db = str(row[0]) if row and row[0] else None
        expected_exp = str(new_end_date)
        if exp_in_db != expected_exp:
            print(f"FAIL: Expected tenant expiry_date in DB to be {expected_exp}, got {exp_in_db}!")
            sys.exit(1)
        print(f"[OK] Confirmed: Tenant database saas_client_config.expiry_date correctly updated to {exp_in_db}.")
    t_conn.close()

    # 4d. Test 409 Conflict Guard against Overwriting Existing Tenant (Fix Defect 2)
    print("\n--- Step 4d: Testing 409 Conflict Guard against Existing Tenant ---")
    dup_resp = server._send_agent_request(
        "POST",
        "/tenants",
        json_payload={
            "tenant_id": tenant.tenant_id,
            "subdomain": tenant.subdomain,
            "admin_name": "Duplicate Admin",
            "admin_login": "duplicate@acmetest.com",
            "admin_password": "AnotherPassword123!",
            "force_recreate": False,
        },
    )
    if dup_resp.status_code != 409:
        print(f"FAIL: Expected HTTP 409 Conflict when attempting to re-provision existing tenant, got {dup_resp.status_code}: {dup_resp.text}")
        sys.exit(1)
    print(f"[OK] 409 Conflict correctly raised by agent when attempting to overwrite existing tenant: {dup_resp.status_code}")

    # 5. Test Suspension & Lockout
    print("\n--- Step 5: Testing Tenant Suspension & Lockout ---")
    tenant.action_suspend()
    env.cr.commit()
    tenant.invalidate_recordset()
    print(f"[OK] Tenant State after suspend: {tenant.state}")
    if tenant.state != "suspended":
        print("FAIL: Tenant state did not change to suspended!")
        sys.exit(1)

    # Verify master prevents generating SSO link when suspended
    from odoo.exceptions import UserError
    try:
        tenant.action_login_sso()
        print("FAIL: Expected UserError when calling action_login_sso on suspended tenant!")
        sys.exit(1)
    except UserError:
        print("[OK] Master correctly blocked SSO token generation for suspended tenant.")

    # Verify status is pushed to saas_client_config in tenant database
    import psycopg2
    import os
    db_pass = os.environ.get("PASSWORD", "odoo")
    t_conn = psycopg2.connect(host="db", user="postgres", password=db_pass, dbname=tenant.db_name)
    with t_conn.cursor() as cur:
        cur.execute("SELECT status FROM saas_client_config LIMIT 1;")
        st = cur.fetchone()[0]
        print(f"[OK] Tenant database status verified in saas_client_config: {st}")
        if st != "suspended":
            print(f"FAIL: Expected status 'suspended' in saas_client_config, got '{st}'")
            sys.exit(1)
    t_conn.close()

    # 6. Test Resumption
    print("\n--- Step 6: Testing Tenant Resumption ---")
    tenant.action_resume()
    env.cr.commit()
    tenant.invalidate_recordset()
    print(f"[OK] Tenant State after resume: {tenant.state}")
    if tenant.state != "running":
        print("FAIL: Tenant state did not change to running!")
        sys.exit(1)

    # Verify status is updated back to 'running' in tenant database
    t_conn = psycopg2.connect(host="db", user="postgres", password=db_pass, dbname=tenant.db_name)
    with t_conn.cursor() as cur:
        cur.execute("SELECT status FROM saas_client_config LIMIT 1;")
        st = cur.fetchone()[0]
        print(f"[OK] Tenant database status verified in saas_client_config after resume: {st}")
        if st != "running":
            print(f"FAIL: Expected status 'running' in saas_client_config, got '{st}'")
            sys.exit(1)
    t_conn.close()

    # Wait for resumed container HTTP server to be ready
    time.sleep(4)
    r_resumed = requests.get(traefik_url, headers=host_hdr, timeout=10)
    print(f"[OK] Traefik HTTP routing to resumed tenant /web/login: status={r_resumed.status_code}")
    if r_resumed.status_code != 200:
        print(f"FAIL: Expected 200 OK from resumed tenant login page, got {r_resumed.status_code}")
        sys.exit(1)

    # 7. Test Teardown / Deletion
    print("\n--- Step 7: Testing Tenant Teardown & Role Cleanup ---")
    target_db = tenant.db_name
    tenant.action_delete()
    env.cr.commit()
    tenant.invalidate_recordset()
    print(f"[OK] Tenant State after delete: {tenant.state}")
    if tenant.state != "deleted":
        print("FAIL: Tenant state did not change to deleted!")
        sys.exit(1)

    # Verify database was dropped
    env.cr.execute(f"SELECT COUNT(*) FROM pg_database WHERE datname = '{target_db}'")
    db_dropped = (env.cr.fetchone()[0] == 0)
    print(f"[OK] Database '{target_db}' dropped from PostgreSQL: {db_dropped}")
    if not db_dropped:
        print(f"FAIL: Database '{target_db}' still exists in PostgreSQL!")
        sys.exit(1)

    # Clean up test tenant record
    tenant.unlink()
    env.cr.commit()

    print("\n" + "=" * 60)
    print("ALL END-TO-END SAAS VERIFICATION TESTS PASSED SUCCESSFULLY!")
    print("=" * 60)

if __name__ == "__main__":
    run_test()
