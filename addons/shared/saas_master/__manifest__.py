# -*- coding: utf-8 -*-
{
    "name": "Easorar SaaS Master Platform",
    "version": "19.0.1.0.0",
    "category": "SaaS",
    "summary": "Master SaaS control center: plans, servers, tenant lifecycle, and contracts",
    "description": """
Easorar SaaS Master Platform
============================
Central control center for the multi-tenant Odoo SaaS platform:
* Manage subscription plans and bundle business addons.
* Manage host servers running the Easorar SaaS Agent.
* Automated provisioning of isolated Docker containers and PostgreSQL databases.
* Customer tenant lifecycle: Provision, Suspend, Resume, Reset, and One-Click SSO Login.
* Styled with the Easorar Theme design system.
    """,
    "author": "Jetsoft",
    "license": "LGPL-3",
    "depends": ["base", "web", "mail", "portal", "account", "zgil_theme"],
    "data": [
        "security/saas_security.xml",
        "security/ir.model.access.csv",
        "data/saas_master_bootstrap.xml",
        "data/saas_master_cron.xml",
        "data/mail_template_data.xml",
        "views/saas_server_views.xml",
        "views/saas_plan_views.xml",
        "views/saas_tenant_views.xml",
        "views/saas_contract_views.xml",
        "views/saas_job_views.xml",
        "views/saas_module_catalog_views.xml",
        "views/saas_menus.xml",
        "views/portal_templates.xml",
        "views/onboarding_templates.xml",
        "views/landing_templates.xml",
    ],
    "installable": True,
    "application": True,
    "auto_install": False,
}
