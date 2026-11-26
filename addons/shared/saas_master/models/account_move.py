# -*- coding: utf-8 -*-
from odoo import models, fields

class AccountMove(models.Model):
    _inherit = "account.move"

    saas_contract_id = fields.Many2one("saas.contract", string="SaaS Contract", index=True)
    saas_settled = fields.Boolean(
        string="SaaS Subscription Settled",
        default=False,
        copy=False,
        help="Guards against duplicate subscription renewals on invoice recomputes",
    )

    def write(self, vals):
        res = super().write(vals)
        if "payment_state" in vals:
            for move in self:
                # Strictly require 'paid' (not 'in_payment') and guard against duplicate settlement
                if move.payment_state == "paid" and move.saas_contract_id and not move.saas_settled:
                    move.saas_settled = True
                    move.saas_contract_id.action_settle_payment(move)
        return res
