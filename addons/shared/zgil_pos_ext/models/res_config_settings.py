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
    pos_zgil_max_cashier_discount_pct = fields.Float(
        related="pos_config_id.zgil_max_cashier_discount_pct",
        readonly=False,
    )
    pos_zgil_supervisor_variance_limit = fields.Float(
        related="pos_config_id.zgil_supervisor_variance_limit",
        readonly=False,
    )
    pos_zgil_block_negative_stock = fields.Boolean(
        related="pos_config_id.zgil_block_negative_stock",
        readonly=False,
    )
    pos_zgil_block_expired_lots = fields.Boolean(
        related="pos_config_id.zgil_block_expired_lots",
        readonly=False,
    )
