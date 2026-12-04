# -*- coding: utf-8 -*-
from odoo import api, models


class PosOrder(models.Model):
    _inherit = "pos.order"

    @api.model
    def check_pos_credit_limit(self, partner_id, additional_amount=0.0):
        if not partner_id:
            return True
        partner = self.env["res.partner"].browse(partner_id)
        if partner.exists():
            partner._check_zgil_credit_limit(additional_amount=additional_amount)
        return True

    @api.model
    def _process_order(self, order, existing_order):
        if not self.env.context.get("zgil_credit_override") and order.get("state") != "draft":
            partner_id = order.get("partner_id")
            if partner_id:
                pay_later_amount = 0.0
                for pm_cmd in order.get("payment_ids") or []:
                    if isinstance(pm_cmd, (list, tuple)) and len(pm_cmd) >= 3 and isinstance(pm_cmd[2], dict):
                        pm_id = pm_cmd[2].get("payment_method_id")
                        amt = pm_cmd[2].get("amount", 0.0) or 0.0
                        if pm_id and amt > 0:
                            pm = self.env["pos.payment.method"].browse(pm_id)
                            if pm.exists() and pm.type == "pay_later":
                                pay_later_amount += amt
                if pay_later_amount > 0:
                    self.env["res.partner"].browse(partner_id)._check_zgil_credit_limit(
                        additional_amount=pay_later_amount
                    )
        return super()._process_order(order, existing_order)
