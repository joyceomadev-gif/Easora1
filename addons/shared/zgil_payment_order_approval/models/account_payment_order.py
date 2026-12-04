# -*- coding: utf-8 -*-
from odoo import models, _
from odoo.exceptions import ValidationError


class AccountPaymentOrder(models.Model):
    _name = "account.payment.order"
    _inherit = ["account.payment.order", "tier.validation"]
    _state_from = ["draft"]
    _state_to = ["open", "generated"]
    _tier_validation_manual_config = False

    def _check_payment_order_tier(self):
        for order in self:
            if order.state not in self._state_from:
                continue
            order.invalidate_recordset(["review_ids", "need_validation", "validation_status"])
            if order.review_ids:
                if order.validation_status != "validated":
                    raise ValidationError(
                        _("Payment order %s requires tier approval before confirmation.")
                        % order.display_name
                    )
            elif order.need_validation:
                raise ValidationError(
                    _("Payment order %s requires tier validation before confirmation.")
                    % order.display_name
                )

    def draft2open(self):
        self._check_payment_order_tier()
        return super().draft2open()

    def open2generated(self):
        self._check_payment_order_tier()
        return super().open2generated()
