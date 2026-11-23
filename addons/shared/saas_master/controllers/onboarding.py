# -*- coding: utf-8 -*-
import re
from odoo import http, _
from odoo.http import request

RESERVED_SUBDOMAINS = {
    "www", "admin", "api", "app", "mail", "portal", "master",
    "localhost", "root", "dev", "staging", "saas", "dashboard",
}

class SaasOnboardingController(http.Controller):

    # Fix Medium: Odoo 19 type='jsonrpc' replacing deprecated type='json'
    @http.route("/saas/check_subdomain", type="jsonrpc", auth="public", methods=["POST"])
    def check_subdomain(self, subdomain):
        sub = (subdomain or "").strip().lower()
        if len(sub) < 3:
            return {"available": False, "reason": _("Subdomain must be at least 3 characters long.")}
        # Fix C2: Cap subdomain to 23 chars so f"tenant-{subdomain}" <= 30 chars
        if len(sub) > 23:
            return {"available": False, "reason": _("Subdomain cannot exceed 23 characters.")}
        if not re.match(r"^[a-z0-9][a-z0-9-]*[a-z0-9]$", sub):
            return {"available": False, "reason": _("Only lowercase letters, numbers, and hyphens are allowed.")}
        if sub in RESERVED_SUBDOMAINS:
            return {"available": False, "reason": _("This subdomain is reserved.")}

        existing = request.env["saas.tenant"].sudo().search_count([
            ("subdomain", "=", sub),
            ("state", "!=", "deleted"),
        ])
        if existing > 0:
            return {"available": False, "reason": _("This subdomain is already taken.")}

        return {"available": True, "reason": _("Subdomain is available!")}

    @http.route("/saas/signup", type="http", auth="public", website=True, methods=["GET", "POST"])
    def signup(self, **post):
        if request.httprequest.method == "POST":
            company_name = post.get("company_name", "").strip()
            contact_name = post.get("contact_name", "").strip() or company_name
            contact_email = post.get("contact_email", "").strip()
            subdomain = post.get("subdomain", "").strip().lower()
            try:
                plan_id = int(post.get("plan_id", 0))
            except (ValueError, TypeError):
                plan_id = 0

            errors = []
            if not company_name:
                errors.append(_("Company name is required."))
            if not contact_email or "@" not in contact_email:
                errors.append(_("A valid email address is required."))
            if not subdomain:
                errors.append(_("Subdomain is required."))

            plan = request.env["saas.plan"].sudo().browse(plan_id)
            if not plan.exists() or not plan.active:
                errors.append(_("Please select a valid active subscription plan."))

            # Validate subdomain
            check = self.check_subdomain(subdomain)
            if not check["available"]:
                errors.append(check["reason"])

            if errors:
                plans = request.env["saas.plan"].sudo().search([("active", "=", True)])
                return request.render("saas_master.saas_signup_template", {
                    "plans": plans,
                    "errors": errors,
                    "form_data": post,
                })

            # 1. Create or find Partner
            Partner = request.env["res.partner"].sudo()
            partner = Partner.search([("email", "=", contact_email)], limit=1)
            if not partner:
                partner = Partner.create({
                    "name": contact_name,
                    "company_name": company_name,
                    "email": contact_email,
                })

            # 2. Pick active server with available capacity (strictly current_tenants < max_tenants)
            candidate_servers = request.env["saas.server"].sudo().search([
                ("active", "=", True),
                ("status", "in", ("online", "degraded")),
            ], order="current_tenants asc")
            available_servers = candidate_servers.filtered(lambda s: s.current_tenants < s.max_tenants)
            server = available_servers[:1]

            if not server:
                all_active = request.env["saas.server"].sudo().search([("active", "=", True)], order="current_tenants asc")
                available_active = all_active.filtered(lambda s: s.current_tenants < s.max_tenants)
                server = available_active[:1]

            if not server:
                errors.append(_("All host clusters are currently at maximum capacity. Please contact support."))
                plans = request.env["saas.plan"].sudo().search([("active", "=", True)])
                return request.render("saas_master.saas_signup_template", {
                    "plans": plans,
                    "errors": errors,
                    "form_data": post,
                })

            # 3. Create Tenant Record
            tenant = request.env["saas.tenant"].sudo().create({
                "name": company_name,
                "tenant_id": f"tenant-{subdomain}",
                "subdomain": subdomain,
                "partner_id": partner.id,
                "plan_id": plan.id,
                "server_id": server.id,
                "admin_login": contact_email,
                "state": "draft",
            })

            # 4. Create Linked Contract with explicit trial end_date (Fix H4)
            from odoo import fields
            today = fields.Date.today()
            is_trial = (plan.trial_days or 0) > 0
            end_date = fields.Date.add(today, days=plan.trial_days) if is_trial else False

            contract = request.env["saas.contract"].sudo().create({
                "name": f"SUB-{subdomain.upper()}",
                "partner_id": partner.id,
                "plan_id": plan.id,
                "tenant_id": tenant.id,
                "state": "trial" if is_trial else "open",
                "start_date": today,
                "end_date": end_date,
                "user_limit": plan.included_users,
            })
            tenant.contract_id = contract.id

            # 5. Enqueue Asynchronous Provisioning via Agent (Fix H5 & C4)
            tenant.action_queue_provision(admin_password=post.get("admin_password"))

            # Fix H7: Redirect using unguessable access_token
            return request.redirect(f"/saas/provisioning/{tenant.access_token}")

        # GET request
        plans = request.env["saas.plan"].sudo().search([("active", "=", True)])
        return request.render("saas_master.saas_signup_template", {
            "plans": plans,
            "errors": [],
            "form_data": {},
        })

    # Fix H7: Token-based URL to prevent numeric ID enumeration
    @http.route("/saas/provisioning/<string:access_token>", type="http", auth="public", website=True)
    def provisioning_status(self, access_token, **kw):
        tenant = request.env["saas.tenant"].sudo().search([("access_token", "=", access_token)], limit=1)
        if not tenant:
            return request.redirect("/saas/signup")

        return request.render("saas_master.saas_provisioning_progress_template", {
            "tenant": tenant,
        })

    # Fix H7 & Medium: Token-based status check to prevent unauthorized polling
    @http.route("/saas/tenant_status/<string:access_token>", type="jsonrpc", auth="public")
    def get_tenant_status(self, access_token):
        tenant = request.env["saas.tenant"].sudo().search([("access_token", "=", access_token)], limit=1)
        if not tenant:
            return {"found": False}

        return {
            "found": True,
            "state": tenant.state,
            "url": tenant.url,
            "subdomain": tenant.subdomain,
        }
