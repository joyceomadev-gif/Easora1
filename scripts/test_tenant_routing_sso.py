#!/usr/bin/env python3
"""
Test Tenant HTTP Routing, tmpfs isolation, and SSO Authentication
"""
import sys
import time

def run():
    Server = env["saas.server"]
    Tenant = env["saas.tenant"]
    Job = env["saas.job"]
    Plan = env["saas.plan"]

    server = Server.search([("active", "=", True)], limit=1)
    plan = Plan.search([("code", "=", "PLAN-RETAIL")], limit=1)

    # Clean existing
    existing = Tenant.search([("subdomain", "=", "livecorp")])
    if existing:
        try:
            existing.action_delete()
        except Exception:
            pass
        existing.unlink()
        env.cr.commit()

    partner = env["res.partner"].create({
        "name": "LiveCorp Admin",
        "email": "owner@livecorp.com",
        "is_company": True,
    })

    tenant = Tenant.create({
        "name": "LiveCorp Instance",
        "tenant_id": "tenant-livecorp",
        "subdomain": "livecorp",
        "admin_login": "owner@livecorp.com",
        "partner_id": partner.id,
        "plan_id": plan.id,
        "server_id": server.id,
    })

    contract = env["saas.contract"].create({
        "name": "SUB-LIVECORP",
        "partner_id": partner.id,
        "plan_id": plan.id,
        "tenant_id": tenant.id,
        "state": "trial",
        "start_date": time.strftime("%Y-%m-%d"),
        "end_date": "2026-12-31",
    })
    tenant.contract_id = contract.id
    env.cr.commit()

    tenant.action_queue_provision(admin_password="SuperSecretPassword123!")
    env.cr.commit()

    Job._cron_process_jobs()
    env.cr.commit()

    tenant.invalidate_recordset()
    print(f"LIVECORP_STATE={tenant.state}")
    print(f"LIVECORP_CONTAINER={tenant.container_id}")
    print(f"LIVECORP_URL={tenant.url}")
    print(f"LIVECORP_DB={tenant.db_name}")

    sso_action = tenant.action_login_sso()
    print(f"LIVECORP_SSO_URL={sso_action.get('url')}")

if __name__ == "__main__":
    run()
