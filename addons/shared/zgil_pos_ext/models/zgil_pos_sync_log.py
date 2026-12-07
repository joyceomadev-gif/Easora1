# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ZgilPosSyncLog(models.Model):
    _name = "zgil.pos.sync.log"
    _description = "POS Offline Order Sync Monitor"
    _order = "create_date desc, id desc"

    name = fields.Char(string="Order Reference / UUID", required=True, index=True)
    session_id = fields.Many2one("pos.session", string="POS Session", index=True, ondelete="set null")
    config_id = fields.Many2one(
        related="session_id.config_id",
        string="POS Config",
        store=True,
        index=True,
    )
    order_id = fields.Many2one("pos.order", string="POS Order", index=True, ondelete="set null")
    cashier_id = fields.Many2one("hr.employee", string="Cashier")
    state = fields.Selection(
        [
            ("pending", "Pending"),
            ("synced", "Synced"),
            ("failed", "Failed"),
        ],
        string="Sync Status",
        default="pending",
        required=True,
        index=True,
    )
    error_message = fields.Text(string="Error Details")
    payload_json = fields.Text(string="Order Payload")
    retry_count = fields.Integer(string="Retry Count", default=0)
    last_attempt_at = fields.Datetime(string="Last Attempt", default=fields.Datetime.now)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=lambda self: self.env.company,
        index=True,
    )

    @api.model
    def log_sync_event(self, vals):
        vals = dict(vals or {})
        session_id = vals.get("session_id")
        if session_id and not vals.get("company_id"):
            session = self.env["pos.session"].sudo().browse(session_id)
            if session.exists():
                vals["company_id"] = session.company_id.id
        vals.setdefault("last_attempt_at", fields.Datetime.now())
        return self.create(vals)

    def action_mark_synced(self):
        self.write({
            "state": "synced",
            "error_message": False,
            "last_attempt_at": fields.Datetime.now(),
        })
        return True

    def action_mark_failed(self, error_msg=""):
        for rec in self:
            rec.write({
                "state": "failed",
                "error_message": error_msg or rec.error_message,
                "retry_count": rec.retry_count + 1,
                "last_attempt_at": fields.Datetime.now(),
            })
        return True
