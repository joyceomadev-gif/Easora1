# -*- coding: utf-8 -*-
from odoo import api, models, _
from odoo.exceptions import ValidationError


class StockPicking(models.Model):
    _name = "stock.picking"
    _inherit = ["stock.picking", "tier.validation"]
    _state_from = ["assigned", "confirmed"]
    _state_to = ["done"]
    _tier_validation_manual_config = False

    @api.depends("picking_type_code")
    def _compute_need_validation(self):
        super()._compute_need_validation()
        for rec in self:
            if rec.picking_type_code != "internal":
                rec.need_validation = False

    def _check_state_conditions(self, vals):
        self.ensure_one()
        if self.picking_type_code != "internal":
            return False
        return super()._check_state_conditions(vals)

    def _get_under_validation_exceptions(self):
        return super()._get_under_validation_exceptions() + [
            "move_ids",
            "move_line_ids",
            "date_done",
            "priority",
        ]

    def button_validate(self):
        for rec in self:
            if rec.picking_type_code != "internal":
                continue
            rec.invalidate_recordset(["review_ids", "need_validation", "validation_status"])
            if rec.review_ids:
                if rec.validation_status != "validated":
                    raise ValidationError(
                        _("Internal transfer %s requires tier approval before validation.") % rec.display_name
                    )
            elif rec.need_validation:
                raise ValidationError(
                    _("Internal transfer %s requires tier validation before it can be validated.") % rec.display_name
                )
        return super().button_validate()
