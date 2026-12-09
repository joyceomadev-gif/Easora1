# -*- coding: utf-8 -*-
from odoo import models, _
from odoo.exceptions import ValidationError


class ResPartner(models.Model):
    _inherit = "res.partner"

    def _check_zgil_credit_limit(self, additional_amount=0.0):
        """Unified AR-04 / POS-47 credit limit check. Skipped when credit_limit <= 0."""
        for partner in self:
            commercial = partner.sudo().commercial_partner_id
            limit = commercial.credit_limit or 0.0
            if limit <= 0.0:
                continue
            current_credit = (commercial.credit or 0.0) + (commercial.credit_to_invoice or 0.0)
            projected = current_credit + (additional_amount or 0.0)
            if projected > limit + 1e-6:
                raise ValidationError(
                    _(
                        "Credit limit exceeded for %s: current receivable %.2f + new %.2f = %.2f > limit %.2f."
                    )
                    % (commercial.display_name, current_credit, additional_amount or 0.0, projected, limit)
                )
        return True
