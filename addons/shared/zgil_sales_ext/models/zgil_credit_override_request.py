# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class ZgilCreditOverrideRequest(models.Model):
    _name = "zgil.credit.override.request"
    _description = "Customer Credit Limit Override Request (AR-05)"
    _inherit = ["mail.thread", "tier.validation"]
    _state_from = ["draft"]
    _state_to = ["approved"]
    _tier_validation_manual_config = False

    name = fields.Char(string="Reference", required=True, default="New", copy=False)
    sale_order_id = fields.Many2one("sale.order", string="Sales Order", required=True, ondelete="cascade")
    partner_id = fields.Many2one("res.partner", related="sale_order_id.partner_id", store=True, readonly=True)
    company_id = fields.Many2one("res.company", related="sale_order_id.company_id", store=True, readonly=True)
    currency_id = fields.Many2one("res.currency", related="sale_order_id.currency_id", readonly=True)
    requested_amount = fields.Monetary(related="sale_order_id.amount_total", string="Order Amount", readonly=True)
    reason = fields.Text(string="Override Reason", required=True)
    state = fields.Selection(
        [("draft", "Draft"), ("approved", "Approved"), ("rejected", "Rejected")],
        string="Status",
        default="draft",
        readonly=True,
        copy=False,
        tracking=True,
    )

    def action_approve(self):
        for rec in self:
            if rec.state != "draft":
                raise ValidationError(_("Only draft override requests can be approved."))
            rec.invalidate_recordset(["review_ids", "need_validation", "validation_status"])
            if rec.review_ids:
                if rec.validation_status != "validated":
                    raise ValidationError(
                        _("Credit override request %s requires tier approval before approval.")
                        % rec.display_name
                    )
            elif rec.need_validation:
                raise ValidationError(
                    _("Credit override request %s requires tier validation before approval.")
                    % rec.display_name
                )
            rec.state = "approved"
            rec.sale_order_id.sudo().write({
                "zgil_credit_override": True,
                "zgil_credit_override_user_id": self.env.user.id,
            })
        return True

    def action_reject(self):
        for rec in self:
            if rec.state == "approved":
                raise ValidationError(_("Approved override requests cannot be rejected."))
            rec.state = "rejected"
        return True
