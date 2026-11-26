# -*- coding: utf-8 -*-
import json
import time
import secrets
import hmac
import hashlib
import requests
import os
from odoo import models, fields, api, exceptions, _

class SaasServer(models.Model):
    _name = "saas.server"
    _description = "SaaS Host Server Registry"
    _inherit = ["mail.thread"]

    name = fields.Char(string="Server Name", required=True, tracking=True)
    agent_url = fields.Char(string="Agent API URL", default="http://saas-agent:8000", required=True)
    secret = fields.Char(
        string="Agent Secret Key",
        default=lambda self: os.getenv("AGENT_SECRET") or secrets.token_hex(32),
        required=True,
    )
    server_type = fields.Selection(
        [("local", "Local Docker Host"), ("remote", "Remote Host")],
        string="Server Type",
        default="local",
        required=True,
    )
    max_tenants = fields.Integer(string="Max Tenants Capacity", default=50)
    current_tenants = fields.Integer(string="Current Tenants", compute="_compute_tenant_counts", store=True)
    active = fields.Boolean(string="Active", default=True)
    status = fields.Selection(
        [("online", "Online"), ("offline", "Offline"), ("degraded", "Degraded")],
        string="Agent Health",
        default="offline",
        tracking=True,
    )
    tenant_ids = fields.One2many("saas.tenant", "server_id", string="Tenants")

    @api.depends("tenant_ids.state")
    def _compute_tenant_counts(self):
        for server in self:
            server.current_tenants = len(server.tenant_ids.filtered(lambda t: t.state in ("running", "suspended")))

    def _send_agent_request(self, method: str, endpoint: str, json_payload: dict = None, timeout: int = 30):
        """Constructs an HMAC-SHA256 authenticated HTTP request to the SaaS Provisioning Agent"""
        self.ensure_one()
        clean_endpoint = "/" + endpoint.lstrip("/")
        url = f"{self.agent_url.rstrip('/')}{clean_endpoint}"
        
        # Prepare body and hash
        if json_payload is not None:
            body_bytes = json.dumps(json_payload, separators=(',', ':')).encode("utf-8")
        else:
            body_bytes = b""
        body_hash = hashlib.sha256(body_bytes).hexdigest()

        # Timestamp and Nonce
        ts = str(int(time.time()))
        nonce = secrets.token_hex(16)

        # Canonical signature string: METHOD:PATH:TIMESTAMP:NONCE:BODY_HASH
        canonical = f"{method.upper()}:{clean_endpoint}:{ts}:{nonce}:{body_hash}".encode("utf-8")
        
        # Allow environment AGENT_SECRET to cleanly configure local agent communication
        import os
        env_secret = os.getenv("AGENT_SECRET")
        if self.server_type == "local" and env_secret:
            effective_secret = env_secret
        else:
            effective_secret = self.secret or env_secret or ""
        secret_bytes = effective_secret.encode("utf-8")
        signature = hmac.new(secret_bytes, canonical, hashlib.sha256).hexdigest()

        headers = {
            "Content-Type": "application/json",
            "X-Signature": signature,
            "X-Timestamp": ts,
            "X-Nonce": nonce,
        }

        try:
            res = requests.request(
                method=method.upper(),
                url=url,
                data=body_bytes if body_bytes else None,
                headers=headers,
                timeout=timeout,
            )
            return res
        except requests.RequestException as e:
            raise exceptions.UserError(_("Failed to contact SaaS Agent at %s: %s") % (url, str(e)))

    def action_ping_agent(self):
        self.ensure_one()
        try:
            res = requests.get(f"{self.agent_url.rstrip('/')}/health", timeout=5)
            if res.status_code == 200:
                data = res.json()
                self.status = "online" if data.get("status") == "healthy" else "degraded"
                return {
                    "type": "ir.actions.client",
                    "tag": "display_notification",
                    "params": {
                        "title": _("Agent Connected"),
                        "message": _("Agent is healthy! Active tenants on host: %s") % data.get("active_tenants", 0),
                        "type": "success",
                        "sticky": False,
                    },
                }
            else:
                self.status = "degraded"
                raise exceptions.UserError(_("Agent returned error: HTTP %s") % res.status_code)
        except Exception as e:
            self.status = "offline"
            raise exceptions.UserError(_("Failed to connect to SaaS Agent at %s: %s") % (self.agent_url, str(e)))
