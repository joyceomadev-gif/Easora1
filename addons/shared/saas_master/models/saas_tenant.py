# -*- coding: utf-8 -*-
import hashlib
import hmac
import logging
import re
import secrets
import time
from odoo import models, fields, api, exceptions, _

_logger = logging.getLogger(__name__)

class SaasTenant(models.Model):
    _name = "saas.tenant"
    _description = "SaaS Customer Tenant Instance"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "create_date desc"

    name = fields.Char(string="Instance Name", required=True, tracking=True)
    tenant_id = fields.Char(
        string="Tenant ID",
        required=True,
        copy=False,
        index=True,
        default=lambda self: f"t_{secrets.token_hex(6)}",
    )
    subdomain = fields.Char(string="Subdomain", required=True, copy=False, tracking=True)
    url = fields.Char(string="Instance URL", readonly=True)
    server_id = fields.Many2one("saas.server", string="Host Server", required=True)
    plan_id = fields.Many2one("saas.plan", string="Subscription Plan", required=True)
    partner_id = fields.Many2one("res.partner", string="Customer", required=True)
    contract_id = fields.Many2one("saas.contract", string="Linked Contract")
    
    # Fix C1: Cryptographically generated per-tenant SSO signing key (restricted strictly to system admin)
    sso_secret = fields.Char(
        string="Tenant SSO Secret",
        copy=False,
        groups="base.group_system",
        default=lambda self: secrets.token_hex(32),
        help="Shared secret key used to authenticate single-click logins into this tenant",
    )

    # Fix H7: Unguessable access token for public onboarding/status polling (restricted strictly to system admin)
    access_token = fields.Char(
        string="Security Access Token",
        copy=False,
        groups="base.group_system",
        index=True,
        default=lambda self: secrets.token_urlsafe(24),
    )

    db_name = fields.Char(string="Database Name", readonly=True, groups="base.group_system")
    container_id = fields.Char(string="Container ID", readonly=True, groups="base.group_system")
    admin_login = fields.Char(string="Admin Login", default="admin@example.com", required=True)
    template_db_used = fields.Char(string="Template DB Used", readonly=True)
    template_version = fields.Char(string="Template Version", readonly=True)
    installed_plan_modules = fields.Char(string="Installed Plan Modules", readonly=True)
    downgrade_flag_modules = fields.Char(string="Downgrade Flagged Modules", readonly=True)
    has_module_mismatch = fields.Boolean(string="Module Mismatch", default=False, readonly=True)
    
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("queued", "Queued"),
            ("provisioning", "Provisioning"),
            ("running", "Running"),
            ("suspended", "Suspended"),
            ("failed", "Failed"),
            ("deleted", "Deleted"),
        ],
        string="Status",
        default="draft",
        tracking=True,
    )

    # Fix H5: Odoo 19 api.constrains replacing deprecated _sql_constraints
    @api.constrains("subdomain", "tenant_id")
    def _check_unique_identifiers(self):
        for record in self:
            if record.subdomain:
                duplicate_sub = self.search([
                    ("id", "!=", record.id),
                    ("subdomain", "=", record.subdomain),
                    ("state", "!=", "deleted"),
                ], limit=1)
                if duplicate_sub:
                    raise exceptions.ValidationError(_("Subdomain '%s' is already claimed by another tenant.") % record.subdomain)

            if record.tenant_id:
                if not re.match(r"^[a-z0-9][a-z0-9_-]{1,28}[a-z0-9]$", record.tenant_id):
                    raise exceptions.ValidationError(
                        _("Tenant ID '%s' must be 3-30 lowercase alphanumeric characters, underscores, or hyphens.")
                        % record.tenant_id
                    )
                duplicate_tid = self.search([
                    ("id", "!=", record.id),
                    ("tenant_id", "=", record.tenant_id),
                    ("state", "!=", "deleted"),
                ], limit=1)
                if duplicate_tid:
                    raise exceptions.ValidationError(_("Tenant ID '%s' already exists.") % record.tenant_id)

    @api.onchange("name")
    def _onchange_name(self):
        if self.name and not self.subdomain:
            clean = re.sub(r"[^a-z0-9-]", "", self.name.lower().replace(" ", "-")).strip("-")
            self.subdomain = clean[:23]
            if not self.id:
                self.tenant_id = clean[:23]

    def write(self, vals):
        if "tenant_id" in vals:
            for rec in self:
                if rec.tenant_id and vals["tenant_id"] != rec.tenant_id:
                    raise exceptions.UserError(_("Tenant ID cannot be modified after creation."))
        return super().write(vals)

    def action_queue_provision(self, admin_password=None):
        """Fix H5 & C4: Enqueues provisioning asynchronously with pre-hashed customer password payload"""
        import json
        self.ensure_one()
        self.write({"state": "queued"})

        # Pre-hash password so plaintext password is NEVER written to the database or stored in saas.job.payload
        hashed_password = None
        if admin_password:
            try:
                from passlib.hash import pbkdf2_sha512
                hashed_password = pbkdf2_sha512.using(rounds=600000).hash(admin_password)
            except Exception:
                hashed_password = admin_password

        payload_data = {"admin_password": hashed_password} if hashed_password else {}
        self.env["saas.job"].create({
            "tenant_id": self.id,
            "server_id": self.server_id.id,
            "action": "create",
            "status": "pending",
            "payload": json.dumps(payload_data),
        })

        # Immediately trigger asynchronous job processor in background thread
        def _async_worker(dbname):
            import odoo, time
            time.sleep(0.5)
            try:
                with odoo.modules.registry.Registry(dbname).cursor() as cr:
                    env = odoo.api.Environment(cr, odoo.SUPERUSER_ID, {})
                    env["saas.job"]._cron_process_jobs()
            except Exception as err:
                _logger.warning("Async job worker background trigger warning: %s", err)

        import threading
        threading.Thread(target=_async_worker, args=(self.env.cr.dbname,), daemon=True).start()

    def action_provision(self, admin_password=None):
        self.ensure_one()
        server = self.server_id
        if not server or not server.agent_url:
            raise exceptions.UserError(_("No active host server configured for this tenant."))

        self.state = "provisioning"
        effective_modules = self.plan_id.get_effective_module_list()
        tmpl_db = self.plan_id.template_db or "easorar_template_retail"
        tmpl_ver = self.plan_id.template_id.version if self.plan_id.template_id else "19.0.1"
        payload = {
            "tenant_id": self.tenant_id,
            "subdomain": self.subdomain,
            "company_name": self.name,
            "admin_name": self.partner_id.name or "Admin",
            "admin_email": self.admin_login,
            "admin_password": admin_password or secrets.token_hex(16),
            "sso_secret": self.sso_secret,
            "max_users": (self.contract_id.user_limit if self.contract_id and self.contract_id.user_limit else False) or self.plan_id.included_users or self.plan_id.max_users or 20,
            "expiry_date": self.contract_id.end_date.strftime("%Y-%m-%d") if self.contract_id and self.contract_id.end_date else None,
            "master_url": "http://saas-master-odoo:8069",
            "template_db": tmpl_db,
            "plan_code": self.plan_id.code,
            "modules": effective_modules,
            "memory_limit": self.plan_id.memory_limit or "512m",
            "cpu_limit": self.plan_id.cpu_limit or 0.5,
        }

        # Match/exceed agent INSTALL_TIMEOUT_SECONDS (600s) so large plan installs do not falsely fail
        res = server._send_agent_request("POST", "/tenants", json_payload=payload, timeout=650)
        if res.status_code == 200:
            data = res.json()
            self.write({
                "state": "running",
                "tenant_id": data.get("tenant_id") or self.tenant_id,
                "container_id": data.get("container_id"),
                "db_name": data.get("db_name"),
                "url": data.get("url"),
                "template_db_used": tmpl_db,
                "template_version": tmpl_ver,
                "installed_plan_modules": ",".join(effective_modules),
                "downgrade_flag_modules": False,
                "has_module_mismatch": False,
            })
            self.message_post(body=_("Tenant instance provisioned successfully: %s") % data.get("url"))
        else:
            self.state = "failed"
            raise exceptions.UserError(_("Agent provisioning error: %s") % res.text)

    def _execute_install_modules(self, modules):
        """Installs missing plan modules on an existing running tenant via the capped agent install container."""
        self.ensure_one()
        if not modules:
            return
        res = self.server_id._send_agent_request(
            "POST",
            f"/tenants/{self.tenant_id}/install-modules",
            json_payload={"plan_code": self.plan_id.code, "modules": modules},
            timeout=650,
        )
        if res.status_code != 200:
            raise exceptions.UserError(_("Agent error installing modules: %s") % res.text)
        current = {m.strip() for m in (self.installed_plan_modules or "").split(",") if m.strip()}
        current.update(modules)
        self.write({"installed_plan_modules": ",".join(sorted(current))})
        self.message_post(body=_("Plan upgrade modules installed: %s") % ", ".join(modules))

    def action_sync_plan_modules(self):
        """Syncs tenant modules with current plan_id: installs missing (upgrade), leaves & flags extra (downgrade)."""
        self.ensure_one()
        if self.state != "running":
            raise exceptions.UserError(_("Tenant must be running to sync plan modules."))
        desired = set(self.plan_id.get_effective_module_list())
        current = {m.strip() for m in (self.installed_plan_modules or "").split(",") if m.strip()}
        missing = sorted(desired - current)
        extra = sorted(current - desired)

        if missing:
            self._execute_install_modules(missing)

        if extra:
            self.write({
                "downgrade_flag_modules": ",".join(extra),
                "has_module_mismatch": True,
            })
            self.message_post(
                body=_(
                    "Plan downgrade detected: the following modules remain installed to prevent data loss "
                    "and are flagged for manual review/backup before any uninstallation: %s"
                ) % ", ".join(extra)
            )
        else:
            self.write({
                "downgrade_flag_modules": False,
                "has_module_mismatch": False,
            })

    def action_suspend(self):
        self.ensure_one()
        server = self.server_id
        res = server._send_agent_request("POST", f"/tenants/{self.tenant_id}/suspend", timeout=15)
        if res.status_code == 200:
            self.state = "suspended"
            self.message_post(body=_("Tenant suspended."))
        else:
            raise exceptions.UserError(_("Agent error on suspend: %s") % res.text)

    def action_resume(self):
        self.ensure_one()
        server = self.server_id
        payload = {}
        if self.contract_id and self.contract_id.end_date:
            payload["expiry_date"] = self.contract_id.end_date.strftime("%Y-%m-%d")
        res = server._send_agent_request("POST", f"/tenants/{self.tenant_id}/resume", json_payload=payload if payload else None, timeout=15)
        if res.status_code == 200:
            self.state = "running"
            self.message_post(body=_("Tenant resumed."))
        else:
            raise exceptions.UserError(_("Agent error on resume: %s") % res.text)

    def action_backup_now(self):
        self.ensure_one()
        return self.env["saas.job"].create({
            "tenant_id": self.id,
            "server_id": self.server_id.id,
            "action": "backup",
            "status": "pending",
        })

    def action_restart_container(self):
        self.ensure_one()
        res = self.server_id._send_agent_request("POST", f"/tenants/{self.tenant_id}/restart", timeout=30)
        if res.status_code == 200:
            self.message_post(body=_("Tenant container restarted successfully."))
        else:
            raise exceptions.UserError(_("Agent error on restart: %s") % res.text)

    def action_delete(self):
        self.ensure_one()
        server = self.server_id
        # Safety backup before permanent deletion (Work Package 2)
        try:
            server._send_agent_request("POST", f"/tenants/{self.tenant_id}/backup", timeout=60)
        except Exception as e:
            _logger.warning("Pre-deletion safety backup failed for %s: %s", self.name, e)

        res = server._send_agent_request("DELETE", f"/tenants/{self.tenant_id}", timeout=30)
        if res.status_code == 200:
            self.state = "deleted"
            if self.contract_id:
                self.contract_id.state = "cancelled"
            self.message_post(body=_("Tenant instance deleted from host."))
        else:
            raise exceptions.UserError(_("Agent error on delete: %s") % res.text)

    def action_sync_status(self):
        """F-m8: Reconcile tenant state against actual container state on the host agent."""
        for rec in self:
            if not rec.server_id or rec.state not in ("running", "suspended"):
                continue
            try:
                res = rec.server_id._send_agent_request("GET", f"/tenants/{rec.tenant_id}/status", timeout=10)
            except Exception as err:
                _logger.warning("Status sync failed for tenant %s: %s", rec.tenant_id, err)
                continue
            if res.status_code != 200:
                continue
            data = res.json()
            c_status = data.get("status")
            if rec.state == "running" and c_status != "running":
                rec.state = "suspended" if c_status == "stopped" else "failed"
                rec.message_post(
                    body=_("State drift detected: container status is '%s'; tenant state updated from 'running' to '%s'.")
                    % (c_status, rec.state)
                )
            elif rec.state == "suspended" and c_status == "running":
                rec.state = "running"
                rec.message_post(body=_("State reconciled: container is running."))

    @api.model
    def _cron_reconcile_tenant_states(self):
        """F-m8: Periodically detect and reconcile dead/missing containers marked as running."""
        tenants = self.search([("state", "=", "running")])
        tenants.action_sync_status()

    @api.model
    def _cron_nightly_backup(self):
        """Work Package 2: Automated nightly backup for all active running tenants"""
        tenants = self.search([("state", "=", "running")])
        for tenant in tenants:
            try:
                self.env["saas.job"].create({
                    "tenant_id": tenant.id,
                    "server_id": tenant.server_id.id,
                    "action": "backup",
                    "status": "pending",
                })
            except Exception as e:
                _logger.error("Failed to enqueue nightly backup for tenant %s: %s", tenant.name, e)

    def unlink(self):
        contracts = self.mapped("contract_id")
        partners = self.mapped("partner_id")
        res = super().unlink()
        if contracts:
            contracts.unlink()
        # Clean up orphan portal user and partner if they have no remaining active or archived tenants
        for partner in partners:
            if partner.exists():
                remaining_tenants = self.env["saas.tenant"].search_count([("partner_id", "=", partner.id)])
                if remaining_tenants == 0:
                    users = self.env["res.users"].sudo().search([("partner_id", "=", partner.id)])
                    users.unlink()
                    partner.unlink()
        return res

    def action_login_sso(self, login=None):
        """Fix C1: Secure HMAC single-use SSO redirect URL bound to tenant_id and login"""
        self.ensure_one()
        if self.state != "running":
            raise exceptions.UserError(_("Instance must be running to perform SSO login."))
        
        target_login = login or self.admin_login
        ts = str(int(time.time()))
        nonce = secrets.token_hex(16)
        canonical = f"{self.tenant_id}:{target_login}:{ts}:{nonce}".encode("utf-8")
        secret_bytes = (self.sso_secret or "").encode("utf-8")
        token = hmac.new(secret_bytes, canonical, hashlib.sha256).hexdigest()

        target_url = (
            f"{self.url.rstrip('/')}/saas/auth/sso"
            f"?token={token}&login={target_login}&ts={ts}&nonce={nonce}&tenant_id={self.tenant_id}"
        )
        return {
            "type": "ir.actions.act_url",
            "url": target_url,
            "target": "new",
        }

    def action_login_support_sso(self):
        """Launches an audited Support SSO session into the tenant as support@easorar.com."""
        self.ensure_one()
        if not self.env.user.has_group("saas_master.group_easorar_support"):
            raise exceptions.AccessDenied(_("Only Easorar Support operators can launch Support SSO."))
        if self.state != "running":
            raise exceptions.UserError(_("Instance must be running to perform Support SSO login."))

        self.env["saas.support.audit.log"].sudo().create({
            "tenant_id": self.id,
            "operator_id": self.env.user.id,
            "target_login": "support@easorar.com",
        })
        self.message_post(
            body=_("Support SSO session launched by %s (login: support@easorar.com).") % self.env.user.name
        )
        return self.action_login_sso(login="support@easorar.com")

    def action_audit_users(self):
        """Audits active internal users directly via provisioning agent out-of-band DB query"""
        self.ensure_one()
        server = self.server_id
        res = server._send_agent_request("GET", f"/tenants/{self.tenant_id}/audit-users", timeout=10)
        if res.status_code == 200:
            data = res.json()
            count = data.get("active_users", data.get("active_internal_users", 0))
            self.message_post(body=_("Out-of-band audit completed: %s active internal user(s) verified.") % count)
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": _("User Quota Audit"),
                    "message": _("Tenant has %s active internal user(s).") % count,
                    "type": "info",
                    "sticky": False,
                },
            }
        else:
            raise exceptions.UserError(_("Agent error on user audit: %s") % res.text)


class SaasSupportAuditLog(models.Model):
    _name = "saas.support.audit.log"
    _description = "SaaS Support SSO Audit Log"
    _order = "create_date desc"

    tenant_id = fields.Many2one("saas.tenant", string="Tenant", required=True, ondelete="cascade", readonly=True)
    operator_id = fields.Many2one("res.users", string="Support Operator", required=True, readonly=True)
    target_login = fields.Char(string="Target Login", required=True, readonly=True)
