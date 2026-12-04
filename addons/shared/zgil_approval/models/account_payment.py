# -*- coding: utf-8 -*-
from odoo import models, _
from odoo.exceptions import ValidationError


class AccountPayment(models.Model):
    _name = "account.payment"
    _inherit = ["account.payment", "tier.validation"]
    _state_from = ["draft"]
    _state_to = ["in_process", "paid", "posted"]
    _tier_validation_manual_config = False

    def _get_under_validation_exceptions(self):
        return super()._get_under_validation_exceptions() + [
            "move_id",
            "is_reconciled",
            "reconciled_invoice_ids",
            "reconciled_bill_ids",
        ]

    def action_post(self):
        for payment in self:
            if payment.state not in self._state_from:
                continue
            payment.invalidate_recordset(["review_ids", "need_validation", "validation_status"])
            if payment.review_ids:
                if payment.validation_status != "validated":
                    raise ValidationError(
                        _("Payment %s requires tier approval before posting.") % payment.display_name
                    )
            elif payment.need_validation:
                raise ValidationError(
                    _("Payment %s requires tier validation before posting.") % payment.display_name
                )
        return super(AccountPayment, self.with_context(skip_validation_check=True)).action_post()
