# -*- coding: utf-8 -*-
from odoo import models, fields, api
import logging

_logger = logging.getLogger(__name__)

class SaasClientConfig(models.Model):
    _name = "saas.client.config"
    _description = "SaaS Client Configuration and Subscription State"

    name = fields.Char(string="Tenant Name", default="Tenant Configuration")
    tenant_id = fields.Char(string="Tenant ID", index=True)
    subdomain = fields.Char(string="Subdomain")
    master_url = fields.Char(string="Master Platform URL")
    secret_token = fields.Char(string="Shared SSO Secret Token")
    max_internal_users = fields.Integer(string="Maximum Internal Users", default=5)
    status = fields.Selection(
        [
            ("running", "Running"),
            ("suspended", "Suspended"),
            ("expired", "Expired"),
        ],
        string="Tenant Status",
        default="running",
        required=True,
    )
    expiry_date = fields.Date(string="Plan Expiry Date")

    @api.model
    def get_config(self):
        config = self.search([], limit=1)
        if not config:
            config = self.create({
                "name": "Default SaaS Config",
                "max_internal_users": 5,
                "status": "running",
            })
        return config

    @api.model
    def _cron_report_telemetry(self):
        """Reports active users and storage usage back to saas_master"""
        config = self.get_config()
        if not config.master_url or not config.secret_token:
            return
        
        user_count = self.env["res.users"].search_count([
            ("share", "=", False),
            ("active", "=", True),
        ])
        _logger.info("SaaS Client Telemetry: Tenant %s has %s active internal users", config.tenant_id, user_count)
        # HTTP call to master reporting endpoint will be plugged in Phase 4
