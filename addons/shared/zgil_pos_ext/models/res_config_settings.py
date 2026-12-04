# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    pos_branch_analytic_account_id = fields.Many2one(
        related="pos_config_id.branch_analytic_account_id",
        readonly=False,
    )
    pos_zgil_variance_tolerance = fields.Float(
        related="pos_config_id.zgil_variance_tolerance",
        readonly=False,
    )
