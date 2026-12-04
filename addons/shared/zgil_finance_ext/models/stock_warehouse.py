# -*- coding: utf-8 -*-
from odoo import api, fields, models


class StockWarehouse(models.Model):
    _inherit = "stock.warehouse"

    branch_analytic_account_id = fields.Many2one(
        "account.analytic.account",
        string="Branch Analytic Account",
        help="Default branch analytic account propagated to stock valuation journal items.",
    )
    analytic_distribution = fields.Json(
        string="Branch Analytic Distribution",
        compute="_compute_analytic_distribution",
        store=True,
        readonly=False,
    )
    analytic_precision = fields.Integer(
        store=False,
        default=lambda self: self.env["decimal.precision"].precision_get("Percentage Analytic"),
    )

    @api.depends("branch_analytic_account_id")
    def _compute_analytic_distribution(self):
        for wh in self:
            if wh.branch_analytic_account_id:
                wh.analytic_distribution = {str(wh.branch_analytic_account_id.id): 100}
            elif not wh.analytic_distribution:
                wh.analytic_distribution = False
