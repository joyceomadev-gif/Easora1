# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class PosOrder(models.Model):
    _inherit = "pos.order"

    def unlink(self):
        for order in self:
            if order.state != "draft":
                raise UserError(
                    _("Paid or finalized POS order '%s' cannot be deleted (PRL-05).") % (order.pos_reference or order.name)
                )
            if not self.env.user.has_group("point_of_sale.group_pos_manager"):
                raise UserError(_("Cashiers are not permitted to delete POS orders (PRL-05)."))
        return super().unlink()


class PosOrderLine(models.Model):
    _inherit = "pos.order.line"

    analytic_distribution = fields.Json(
        string="Analytic Distribution",
        help="Branch analytic distribution inherited from the POS config.",
    )
    analytic_precision = fields.Integer(
        store=False,
        default=lambda self: self.env["decimal.precision"].precision_get("Percentage Analytic"),
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("analytic_distribution") and vals.get("order_id"):
                order = self.env["pos.order"].browse(vals["order_id"])
                if order.session_id.config_id.analytic_distribution:
                    vals["analytic_distribution"] = dict(order.session_id.config_id.analytic_distribution)
        return super().create(vals_list)

    def _prepare_invoice_line(self, **optional_values):
        res = super()._prepare_invoice_line(**optional_values)
        dist = self.analytic_distribution or self.order_id.session_id.config_id.analytic_distribution
        if dist and not res.get("analytic_distribution"):
            res["analytic_distribution"] = dict(dist)
        return res
