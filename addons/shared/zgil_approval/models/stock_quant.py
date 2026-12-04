# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError


class StockQuant(models.Model):
    _name = "stock.quant"
    _inherit = ["stock.quant", "tier.validation"]
    _tier_validation_manual_config = False

    inventory_diff_value = fields.Float(
        string="Adjustment Value",
        compute="_compute_inventory_diff_value",
        help="Absolute value of the pending inventory adjustment (|diff_qty| * standard_price).",
    )
    zgil_approved_diff_value = fields.Float(
        string="Approved Adjustment Value",
        copy=False,
        readonly=True,
        help="Snapshot of adjustment value at tier approval time (INV-33).",
    )
    zgil_approved_qty = fields.Float(
        string="Approved Inventory Quantity",
        copy=False,
        readonly=True,
        help="Snapshot of inventory_quantity at tier approval time (INV-33).",
    )
    zgil_approval_snapshot_set = fields.Boolean(
        string="Approval Snapshot Recorded",
        default=False,
        copy=False,
        readonly=True,
        help="Distinguishes post-upgrade approvals with recorded snapshots from pre-upgrade approvals (RR-m2).",
    )

    @api.depends("inventory_diff_quantity", "product_id.standard_price")
    def _compute_inventory_diff_value(self):
        for quant in self:
            quant.inventory_diff_value = abs(
                (quant.inventory_diff_quantity or 0.0) * (quant.product_id.standard_price or 0.0)
            )

    def _check_state_from_condition(self):
        return True

    def _compute_hide_reviews(self):
        for rec in self:
            rec.hide_reviews = False

    def _allow_to_remove_reviews(self, values):
        return False

    def _check_tier_state_transition(self, vals):
        return False

    def _tier_validation_check_state_on_write(self, vals):
        return

    def _get_under_validation_exceptions(self):
        return super()._get_under_validation_exceptions() + [
            "inventory_quantity",
            "inventory_quantity_set",
            "inventory_diff_quantity",
            "inventory_date",
            "user_id",
            "quantity",
            "reserved_quantity",
            "zgil_approved_diff_value",
            "zgil_approved_qty",
            "zgil_approval_snapshot_set",
        ]

    _PROTECTED_SNAPSHOT_FIELDS = (
        "zgil_approved_diff_value",
        "zgil_approved_qty",
        "zgil_approval_snapshot_set",
    )

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            vals_list = [
                {k: v for k, v in vals.items() if k not in self._PROTECTED_SNAPSHOT_FIELDS}
                for vals in vals_list
            ]
            clean_ctx = {
                k: v
                for k, v in self.env.context.items()
                if k not in tuple(f"default_{f}" for f in self._PROTECTED_SNAPSHOT_FIELDS)
            }
            return super(StockQuant, self.with_context(clean_ctx)).create(vals_list)
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su and any(f in vals for f in self._PROTECTED_SNAPSHOT_FIELDS):
            vals = {k: v for k, v in vals.items() if k not in self._PROTECTED_SNAPSHOT_FIELDS}
            if not vals:
                return True
        return super().write(vals)

    def validate_tier(self):
        res = super().validate_tier()
        for quant in self:
            quant.invalidate_recordset(["validation_status"])
            if quant.validation_status == "validated":
                diff_value = abs(
                    (quant.inventory_diff_quantity or 0.0) * (quant.product_id.standard_price or 0.0)
                )
                quant.sudo().write({
                    "zgil_approved_diff_value": diff_value,
                    "zgil_approved_qty": quant.inventory_quantity,
                    "zgil_approval_snapshot_set": True,
                })
        return res

    def action_apply_inventory(self):
        threshold = float(
            self.env["ir.config_parameter"]
            .sudo()
            .get_param("zgil_approval.inventory_adjustment_threshold", "0.0")
            or 0.0
        )
        for quant in self:
            diff_value = abs(
                (quant.inventory_diff_quantity or 0.0) * (quant.product_id.standard_price or 0.0)
            )
            if diff_value < threshold:
                continue
            quant.invalidate_recordset(["review_ids", "need_validation", "validation_status"])
            if quant.review_ids:
                if quant.validation_status != "validated":
                    raise ValidationError(
                        _("Inventory adjustment for %s (value %.2f >= threshold %.2f) requires tier approval.")
                        % (quant.product_id.display_name, diff_value, threshold)
                    )
                if quant.zgil_approval_snapshot_set and (
                    abs(diff_value - (quant.zgil_approved_diff_value or 0.0)) > 1e-4
                    or abs((quant.inventory_quantity or 0.0) - (quant.zgil_approved_qty or 0.0)) > 1e-4
                ):
                    quant.sudo().review_ids.unlink()
                    quant.sudo().write({
                        "zgil_approved_diff_value": 0.0,
                        "zgil_approved_qty": 0.0,
                        "zgil_approval_snapshot_set": False,
                    })
                    raise ValidationError(
                        _(
                            "Inventory adjustment for %s changed after approval "
                            "(approved value %.2f, current %.2f). Re-approval is required (INV-33)."
                        )
                        % (quant.product_id.display_name, quant.zgil_approved_diff_value, diff_value)
                    )
            elif quant.need_validation:
                raise ValidationError(
                    _("Inventory adjustment for %s (value %.2f >= threshold %.2f) must be tier-validated before applying.")
                    % (quant.product_id.display_name, diff_value, threshold)
                )
        return super().action_apply_inventory()
