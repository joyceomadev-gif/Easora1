# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import AccessError


class SaleOrder(models.Model):
    _inherit = "sale.order"

    zgil_credit_override = fields.Boolean(
        string="Credit Limit Override",
        default=False,
        copy=False,
        readonly=True,
        tracking=True,
    )
    zgil_credit_override_user_id = fields.Many2one(
        "res.users",
        string="Credit Override By",
        readonly=True,
        copy=False,
    )
    zgil_max_discount = fields.Float(
        string="Max Line Discount (%)",
        compute="_compute_zgil_max_discount",
        store=True,
    )

    @api.depends("order_line.discount", "order_line.display_type")
    def _compute_zgil_max_discount(self):
        for order in self:
            discounts = [
                l.discount for l in order.order_line if not l.display_type and l.discount
            ]
            order.zgil_max_discount = max(discounts) if discounts else 0.0

    def _can_override_zgil_credit(self):
        return (
            self.env.su
            or self.env.user.has_group("sales_team.group_sale_manager")
            or self.env.user.has_group("account.group_account_manager")
            or self.env.user.has_group("zgil_approval.group_approval_manager")
            or self.env.user.has_group("base.group_system")
        )

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and not self._can_override_zgil_credit():
            if self.env.context.get("default_zgil_credit_override") or any(
                vals.get("zgil_credit_override") for vals in vals_list
            ):
                raise AccessError(
                    _("Only a Sales/Account/Approval Manager can set a credit limit override.")
                )
        records = super().create(vals_list)
        if not self.env.su and not self._can_override_zgil_credit():
            if any(records.mapped("zgil_credit_override")):
                raise AccessError(
                    _("Only a Sales/Account/Approval Manager can set a credit limit override.")
                )
        return records

    def write(self, vals):
        if "zgil_credit_override" in vals and not self.env.su:
            if not self._can_override_zgil_credit():
                raise AccessError(_("Only a Sales/Account/Approval Manager can set a credit limit override."))
        return super().write(vals)

    def action_zgil_credit_override(self):
        if not self._can_override_zgil_credit():
            raise AccessError(_("Only a Sales/Account/Approval Manager can override a customer credit limit."))
        self.sudo().write({
            "zgil_credit_override": True,
            "zgil_credit_override_user_id": self.env.user.id,
        })
        return True

    def action_confirm(self):
        for order in self:
            if order.zgil_credit_override or (order.review_ids and order.validation_status == "validated"):
                continue
            order.partner_id._check_zgil_credit_limit(additional_amount=order.amount_total)
        return super().action_confirm()
