# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
import logging

_logger = logging.getLogger(__name__)

class SaasContract(models.Model):
    _name = "saas.contract"
    _description = "SaaS Customer Subscription Contract"
    _inherit = ["mail.thread", "mail.activity.mixin"]

    name = fields.Char(string="Contract Ref", required=True, copy=False, default="New")
    partner_id = fields.Many2one("res.partner", string="Customer", required=True)
    plan_id = fields.Many2one("saas.plan", string="Plan", required=True)
    tenant_id = fields.Many2one("saas.tenant", string="Provisioned Instance")
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("trial", "Trial"),
            ("open", "Active (Paid)"),
            ("suspended", "Suspended"),
            ("expired", "Expired"),
            ("cancelled", "Cancelled"),
        ],
        string="Contract Status",
        default="draft",
        tracking=True,
    )
    start_date = fields.Date(string="Start Date", default=fields.Date.today)
    next_invoice_date = fields.Date(string="Next Invoice Date")
    end_date = fields.Date(string="End / Expiry Date")
    user_limit = fields.Integer(string="Allowed Users", default=5)

    def write(self, vals):
        res = super().write(vals)
        if "end_date" in vals:
            for contract in self:
                if contract.tenant_id and contract.tenant_id.state in ("running", "suspended") and contract.end_date:
                    try:
                        agent_res = contract.tenant_id.server_id._send_agent_request(
                            "POST",
                            f"/tenants/{contract.tenant_id.tenant_id}/expiry",
                            json_payload={"expiry_date": contract.end_date.strftime("%Y-%m-%d")},
                            timeout=10,
                        )
                        if agent_res.status_code != 200:
                            _logger.error(
                                "Agent returned status %s syncing expiry date to tenant %s: %s",
                                agent_res.status_code, contract.tenant_id.name, agent_res.text
                            )
                    except Exception as e:
                        _logger.warning("Failed to sync new expiry date to tenant %s: %s", contract.tenant_id.name, e)
        return res

    @api.model
    def _cron_process_subscriptions(self):
        """Daily cron checking for expired trials and overdue subscriptions"""
        today = fields.Date.today()
        _logger.info("Running SaaS Subscription Expiration Cron...")

        # 1. Process expired trials
        expired_trials = self.search([
            ("state", "=", "trial"),
            ("end_date", "<", today),
        ])
        for contract in expired_trials:
            _logger.info("Trial expired for contract %s (Tenant: %s)", contract.name, contract.tenant_id.name)
            contract.state = "expired"
            if contract.tenant_id and contract.tenant_id.state == "running":
                try:
                    contract.tenant_id.action_suspend()
                except Exception as e:
                    _logger.error("Failed to suspend tenant %s on trial expiry: %s", contract.tenant_id.name, e)

        # 2. Process overdue contracts past grace period
        # Future invoice settlement checks can be linked here
