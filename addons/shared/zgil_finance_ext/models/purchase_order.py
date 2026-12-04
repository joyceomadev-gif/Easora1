# -*- coding: utf-8 -*-
from odoo import api, fields, models, _


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    zgil_advance_payment_ids = fields.One2many(
        "account.payment",
        "zgil_purchase_id",
        string="Advance Payments",
    )
    zgil_advance_payment_count = fields.Integer(
        string="Advance Payment Count",
        compute="_compute_zgil_advance_payment_count",
    )

    @api.depends("zgil_advance_payment_ids")
    def _compute_zgil_advance_payment_count(self):
        for order in self:
            order.zgil_advance_payment_count = len(order.zgil_advance_payment_ids)

    def action_view_zgil_advance_payments(self):
        self.ensure_one()
        return {
            "name": _("Advance Payments"),
            "type": "ir.actions.act_window",
            "res_model": "account.payment",
            "view_mode": "list,form",
            "domain": [("zgil_purchase_id", "=", self.id)],
            "context": {
                "default_zgil_purchase_id": self.id,
                "default_partner_id": self.partner_id.id,
                "default_payment_type": "outbound",
                "default_partner_type": "supplier",
            },
        }
