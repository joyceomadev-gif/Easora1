# -*- coding: utf-8 -*-
import re
import time
from odoo import http, _
from odoo.http import request

RESERVED_SUBDOMAINS = {
    "www", "admin", "api", "app", "mail", "portal", "master",
    "localhost", "root", "dev", "staging", "saas", "dashboard",
}

# In-memory IP rate limiter fallback: max 5 signups per hour per IP
SIGNUP_THROTTLE: dict[str, list[float]] = {}

def get_client_ip() -> str:
    # Task 3: Rightmost entry appended by edge proxy (Traefik) or direct remote_addr.
    # Client cannot spoof the rightmost entry appended by reverse proxy.
    forwarded_for = request.httprequest.headers.get("X-Forwarded-For")
    if forwarded_for:
        parts = [p.strip() for p in forwarded_for.split(",") if p.strip()]
        if parts:
            return parts[-1]
    real_ip = request.httprequest.headers.get("X-Real-IP")
    if real_ip and real_ip.strip():
        return real_ip.strip()
    return request.httprequest.remote_addr or "127.0.0.1"

def is_trusted_or_local_ip(ip: str) -> bool:
    # Task 3: Zero IP-based bypass (127.0.0.1/::1 removed).
    # Only internal automated testing with explicit bypass header is permitted.
    import os
    bypass_token = request.httprequest.headers.get("X-SaaS-Bypass-Token")
    expected = os.getenv("AGENT_SECRET", "")
    return bool(expected and bypass_token == expected)

def is_signup_rate_limited(ip: str) -> bool:
    if is_trusted_or_local_ip(ip):
        return False
    try:
        from odoo import fields
        one_hour_ago = fields.Datetime.subtract(fields.Datetime.now(), hours=1)
        count = request.env["saas.signup.attempt"].sudo().search_count([
            ("ip", "=", ip),
            ("attempt_time", ">=", one_hour_ago),
        ])
        return count >= 5
    except Exception:
        now = time.time()
        attempts = [t for t in SIGNUP_THROTTLE.get(ip, []) if now - t < 3600]
        return len(attempts) >= 5

def record_signup_attempt(ip: str):
    if is_trusted_or_local_ip(ip):
        return
    try:
        request.env["saas.signup.attempt"].sudo().create({"ip": ip})
    except Exception:
        now = time.time()
        attempts = [t for t in SIGNUP_THROTTLE.get(ip, []) if now - t < 3600]
        attempts.append(now)
        SIGNUP_THROTTLE[ip] = attempts

from odoo.addons.web.controllers.home import Home

class SaasOnboardingController(Home):

    @http.route("/", type="http", auth="public", website=True)
    def index(self, **kw):
        if request.session.uid and request.env.user and request.env.user.id != request.env.ref("base.public_user").id:
            return request.redirect("/my/instances" if request.env.user.share else "/easorar")
        plans = request.env["saas.plan"].sudo().search([("active", "=", True)])
        base_domain = request.env["ir.config_parameter"].sudo().get_param("saas.base_domain", "localhost")
        return request.render("saas_master.saas_landing_template", {
            "plans": plans,
            "base_domain": base_domain,
        })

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
            client_ip = get_client_ip()
            errors = []

            # Work Package 12: Registration mode control (closed / invite / public)
            reg_mode = request.env["ir.config_parameter"].sudo().get_param("saas.registration_mode", "public")
            if reg_mode == "closed":
                errors.append(_("Self-registration is currently closed. Please contact sales to request access."))
            elif reg_mode == "invite":
                invite_token = post.get("invite_token") or request.params.get("invite")
                expected_token = request.env["ir.config_parameter"].sudo().get_param("saas.invite_token", "")
                if not invite_token or invite_token != expected_token:
                    errors.append(_("A valid invitation code is required to deploy an instance."))

            if is_signup_rate_limited(client_ip):
                errors.append(_("Too many signup requests from your network. Please wait a few minutes before trying again."))

            company_name = post.get("company_name", "").strip()
            contact_name = post.get("contact_name", "").strip() or company_name
            contact_email = post.get("contact_email", "").strip()
            subdomain = post.get("subdomain", "").strip().lower()
            admin_password = post.get("admin_password", "").strip()
            try:
                plan_id = int(post.get("plan_id", 0))
            except (ValueError, TypeError):
                plan_id = 0

            if not company_name:
                errors.append(_("Company name is required."))
            if not contact_email or "@" not in contact_email:
                errors.append(_("A valid email address is required."))
            if not subdomain:
                errors.append(_("Subdomain is required."))
            if not admin_password or len(admin_password) < 8:
                errors.append(_("Password must be at least 8 characters long."))

            plan = request.env["saas.plan"].sudo().browse(plan_id)
            if not plan.exists() or not plan.active:
                errors.append(_("Please select a valid active subscription plan."))

            # Validate subdomain
            check = self.check_subdomain(subdomain)
            if not check["available"]:
                errors.append(check["reason"])

            base_domain = request.env["ir.config_parameter"].sudo().get_param("saas.base_domain", "localhost")
            if errors:
                plans = request.env["saas.plan"].sudo().search([("active", "=", True)])
                return request.render("saas_master.saas_signup_template", {
                    "plans": plans,
                    "errors": errors,
                    "form_data": post,
                    "base_domain": base_domain,
                })

            # 1. Pick active online server with available capacity BEFORE creating user/partner (prevents orphans)
            candidate_servers = request.env["saas.server"].sudo().search([
                ("active", "=", True),
                ("status", "in", ("online", "degraded")),
            ], order="current_tenants asc")
            available_servers = candidate_servers.filtered(lambda s: s.current_tenants < s.max_tenants)
            server = available_servers[:1]

            if not server:
                # Resilient fallback: auto-ping active server to recover status if agent is online
                untested_active = request.env["saas.server"].sudo().search([
                    ("active", "=", True),
                ], order="current_tenants asc")
                for s in untested_active:
                    try:
                        s.action_ping_agent()
                        if s.status in ("online", "degraded") and s.current_tenants < s.max_tenants:
                            server = s
                            break
                    except Exception:
                        pass

            if not server:
                errors.append(_("All host clusters are currently at maximum capacity. Please contact support."))
                plans = request.env["saas.plan"].sudo().search([("active", "=", True)])
                return request.render("saas_master.saas_signup_template", {
                    "plans": plans,
                    "errors": errors,
                    "form_data": post,
                    "base_domain": base_domain,
                })

            # 2. Create or find Partner
            Partner = request.env["res.partner"].sudo()
            partner = Partner.search([("email", "=", contact_email)], limit=1)
            if not partner:
                partner = Partner.create({
                    "name": contact_name,
                    "company_name": company_name,
                    "email": contact_email,
                })

            # 2b. Create portal user on master control plane so customer can access /my/instances
            User = request.env["res.users"].sudo()
            portal_user = User.search([("login", "=", contact_email)], limit=1)
            if not portal_user:
                portal_group = request.env.ref("base.group_portal", raise_if_not_found=False)
                # Odoo 19 uses group_ids rather than deprecated groups_id
                User.create({
                    "name": contact_name,
                    "login": contact_email,
                    "email": contact_email,
                    "partner_id": partner.id,
                    "group_ids": [(4, portal_group.id)] if portal_group else [],
                    "password": admin_password,
                })

            # 3. Create Tenant Record (Catch race conditions gracefully)
            try:
                import secrets
                opaque_tenant_id = f"t_{secrets.token_hex(6)}"
                tenant = request.env["saas.tenant"].sudo().create({
                    "name": company_name,
                    "tenant_id": opaque_tenant_id,
                    "subdomain": subdomain,
                    "partner_id": partner.id,
                    "plan_id": plan.id,
                    "server_id": server.id,
                    "admin_login": contact_email,
                    "state": "draft",
                })
            except Exception as e:
                errors.append(_("This subdomain is no longer available. Please choose another."))
                plans = request.env["saas.plan"].sudo().search([("active", "=", True)])
                return request.render("saas_master.saas_signup_template", {
                    "plans": plans,
                    "errors": errors,
                    "form_data": post,
                    "base_domain": base_domain,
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

            # 6. Record rate-limiting attempt only upon successful creation
            record_signup_attempt(client_ip)

            # Fix H7: Redirect using unguessable access_token
            return request.redirect(f"/saas/provisioning/{tenant.access_token}")

        # GET request
        base_domain = request.env["ir.config_parameter"].sudo().get_param("saas.base_domain", "localhost")
        plans = request.env["saas.plan"].sudo().search([("active", "=", True)])
        try:
            selected_plan_id = int(request.params.get("plan_id", 0))
        except (ValueError, TypeError):
            selected_plan_id = 0

        return request.render("saas_master.saas_signup_template", {
            "plans": plans,
            "errors": [],
            "form_data": {"plan_id": selected_plan_id} if selected_plan_id else {},
            "base_domain": base_domain,
            "selected_plan_id": selected_plan_id,
        })

    # Fix H7: Token-based URL to prevent numeric ID enumeration
    @http.route("/saas/provisioning/<string:access_token>", type="http", auth="public", website=True)
    def provisioning_status(self, access_token, **kw):
        tenant = request.env["saas.tenant"].sudo().search([("access_token", "=", access_token)], limit=1)
        if not tenant:
            return request.redirect("/saas/signup")

        base_domain = request.env["ir.config_parameter"].sudo().get_param("saas.base_domain", "localhost")
        return request.render("saas_master.saas_provisioning_progress_template", {
            "tenant": tenant,
            "base_domain": base_domain,
            "launch_url": f"/saas/launch/{tenant.access_token}",
        })

    # Fix H7 & Medium: Token-based status check to prevent unauthorized polling
    @http.route("/saas/tenant_status/<string:access_token>", type="jsonrpc", auth="public")
    def get_tenant_status(self, access_token):
        tenant = request.env["saas.tenant"].sudo().search([("access_token", "=", access_token)], limit=1)
        if not tenant:
            return {"found": False}

        launch_url = f"/saas/launch/{tenant.access_token}" if tenant.state == "running" else None
        return {
            "found": True,
            "state": tenant.state,
            "url": tenant.url,
            "launch_url": launch_url,
            "subdomain": tenant.subdomain,
        }

    # Direct launch endpoint with instant SSO handoff for provisioned instances
    @http.route("/saas/launch/<string:access_token>", type="http", auth="public", website=True)
    def launch_tenant_instance(self, access_token, **kw):
        tenant = request.env["saas.tenant"].sudo().search([("access_token", "=", access_token)], limit=1)
        if not tenant:
            return request.redirect("/saas/signup")

        if tenant.state != "running":
            return request.redirect(f"/saas/provisioning/{access_token}")

        # Attempt SSO handoff for admin user
        try:
            sso_res = tenant.action_login_sso(login=tenant.admin_login)
            sso_url = sso_res.get("url") if isinstance(sso_res, dict) else None
            if sso_url:
                return request.redirect(sso_url, local=False)
        except Exception as e:
            _logger.warning("SSO launch failed for tenant %s: %s", tenant.tenant_id, e)

        target_url = tenant.url or f"http://{tenant.subdomain}.localhost"
        return request.redirect(target_url, local=False)
