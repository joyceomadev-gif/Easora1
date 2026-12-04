# -*- coding: utf-8 -*-
from odoo import api, fields, models


class PosConfig(models.Model):
    _inherit = "pos.config"

    branch_analytic_account_id = fields.Many2one(
        "account.analytic.account",
        string="Branch Analytic Account",
        help="Default branch analytic account propagated to POS order lines and session closing journal items.",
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
    zgil_variance_tolerance = fields.Float(
        string="Cash Variance Tolerance",
        default=0.0,
        help="Maximum absolute cash register difference allowed without a variance reason. "
             "Set to 0.0 to require a reason for any non-zero difference.",
    )

    @api.depends("branch_analytic_account_id")
    def _compute_analytic_distribution(self):
        for cfg in self:
            if cfg.branch_analytic_account_id:
                cfg.analytic_distribution = {str(cfg.branch_analytic_account_id.id): 100}
            elif not cfg.analytic_distribution:
                cfg.analytic_distribution = False
