# -*- coding: utf-8 -*-
from odoo import models, _
from odoo.exceptions import ValidationError


class PurchaseRequest(models.Model):
    _name = "purchase.request"
    _inherit = ["purchase.request", "tier.validation"]
    _state_from = ["to_approve"]
    _state_to = ["approved"]
    _tier_validation_manual_config = False

    def button_approved(self):
        for req in self:
            if req.state not in self._state_from:
                continue
            req.invalidate_recordset(["review_ids", "need_validation", "validation_status"])
            if req.review_ids:
                if req.validation_status != "validated":
                    raise ValidationError(
                        _("Purchase requisition %s requires tier approval before approval.") % req.display_name
                    )
            elif req.need_validation:
                raise ValidationError(
                    _("Purchase requisition %s requires tier validation before approval.") % req.display_name
                )
        return super().button_approved()
