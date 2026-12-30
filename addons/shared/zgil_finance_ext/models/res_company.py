# -*- coding: utf-8 -*-
from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    zgil_three_way_match_mode = fields.Selection(
        [
            ("none", "Disabled"),
            ("payment_hold", "Flag & Hold Payment"),
            ("block_post", "Block Bill Posting"),
        ],
        string="3-Way Matching Mode",
        default="payment_hold",
        required=True,
    )
    zgil_match_qty_tolerance_pct = fields.Float(
        string="3-Way Match Qty Tolerance (%)",
        default=0.0,
    )
    zgil_match_price_tolerance_pct = fields.Float(
        string="3-Way Match Price Tolerance (%)",
        default=0.0,
    )
    zgil_batch_payment_enabled = fields.Boolean(
        string="Batch Payments",
        default=True,
    )
