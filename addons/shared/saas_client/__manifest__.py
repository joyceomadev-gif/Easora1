# -*- coding: utf-8 -*-
{
    "name": "Easorar SaaS Client Bridge",
    "version": "19.0.1.0.0",
    "category": "SaaS",
    "summary": "Tenant bridge module: enforces user limits, plan restrictions, and SSO login handoff",
    "description": """
Easorar SaaS Client Bridge
==========================
Installed in all tenant instances:
* Enforces hard limits on internal users per subscription plan.
* Locks out instance if contract status is suspended or expired.
* Provides secure HMAC SSO login handoff from master portal.
* Blocks unauthorized uninstallation or tampering by tenant administrators.
    """,
    "author": "Jetsoft",
    "license": "LGPL-3",
    "depends": ["base", "web", "auth_signup"],
    "data": [
        "security/ir.model.access.csv",
        "security/saas_client_security.xml",
        "data/saas_client_cron.xml",
        "views/lockout_templates.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
