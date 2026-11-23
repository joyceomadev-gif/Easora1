# -*- coding: utf-8 -*-
import secrets
import hmac
import hashlib
import time
import re
from odoo import models, fields, api, exceptions, _

class SaasTenant(models.Model):
    _name = "saas.tenant"
    _description = "SaaS Customer Tenant Instance"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "create_date desc"

    name = fields.Char(string="Instance Name", required=True, tracking=True)
    tenant_id = fields.Char(string="Tenant ID", required=True, copy=False, index=True)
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
            self.tenant_id = clean[:23]

    def action_queue_provision(self, admin_password=None):
        """Fix H5 & C4: Enqueues provisioning asynchronously with customer password payload"""
        import json
        self.ensure_one()
        self.write({"state": "queued"})
        payload_data = {"admin_password": admin_password} if admin_password else {}
        self.env["saas.job"].create({
            "tenant_id": self.id,
            "server_id": self.server_id.id,
            "action": "create",
            "status": "pending",
            "payload": json.dumps(payload_data),
        })

    def action_provision(self, admin_password=None):
        self.ensure_one()
        server = self.server_id
        if not server or not server.agent_url:
            raise exceptions.UserError(_("No active host server configured for this tenant."))

        self.state = "provisioning"
        payload = {
            "tenant_id": self.tenant_id,
            "subdomain": self.subdomain,
            "admin_name": self.partner_id.name or "Admin",
            "admin_email": self.admin_login,
            "admin_password": admin_password or secrets.token_hex(16),
            "sso_secret": self.sso_secret,
            "max_users": (self.contract_id.user_limit if self.contract_id and self.contract_id.user_limit else False) or self.plan_id.included_users or self.plan_id.max_users or 20,
            "expiry_date": self.contract_id.end_date.strftime("%Y-%m-%d") if self.contract_id and self.contract_id.end_date else None,
            "master_url": "http://saas-master-odoo:8069",
            "template_db": self.plan_id.template_db or "odoo_template_retail",
            "modules": [m.strip() for m in (self.plan_id.module_names or "").split(",") if m.strip()],
            "memory_limit": "512m",
            "cpu_limit": 0.5,
        }

        # Fix: 180s timeout accommodates plan module bundle installation
        res = server._send_agent_request("POST", "/tenants", json_payload=payload, timeout=180)
        if res.status_code == 200:
            data = res.json()
            self.write({
                "state": "running",
                "container_id": data.get("container_id"),
                "db_name": data.get("db_name"),
                "url": data.get("url"),
            })
            self.message_post(body=_("Tenant instance provisioned successfully: %s") % data.get("url"))
        else:
            self.state = "failed"
            raise exceptions.UserError(_("Agent provisioning error: %s") % res.text)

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

    def action_delete(self):
        self.ensure_one()
        server = self.server_id
        res = server._send_agent_request("DELETE", f"/tenants/{self.tenant_id}", timeout=30)
        if res.status_code == 200:
            self.state = "deleted"
            self.message_post(body=_("Tenant instance deleted from host."))
        else:
            raise exceptions.UserError(_("Agent error on delete: %s") % res.text)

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
