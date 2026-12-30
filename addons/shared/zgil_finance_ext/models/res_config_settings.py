# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    zgil_three_way_match_mode = fields.Selection(
        related="company_id.zgil_three_way_match_mode",
        readonly=False,
    )
    zgil_match_qty_tolerance_pct = fields.Float(
        related="company_id.zgil_match_qty_tolerance_pct",
        readonly=False,
    )
    zgil_match_price_tolerance_pct = fields.Float(
        related="company_id.zgil_match_price_tolerance_pct",
        readonly=False,
    )
    zgil_batch_payment_enabled = fields.Boolean(
        related="company_id.zgil_batch_payment_enabled",
        readonly=False,
    )
