# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    inventory_adjustment_threshold = fields.Float(
        string="Inventory Adjustment Approval Threshold",
        config_parameter="zgil_approval.inventory_adjustment_threshold",
        default=0.0,
        help="Minimum absolute adjustment value (|diff_qty| * standard_price) requiring tier approval. "
             "Set to 0.0 to require approval for every adjustment when a tier definition matches.",
    )
