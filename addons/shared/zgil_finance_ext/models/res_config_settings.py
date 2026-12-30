# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"
    # 3-way matching settings are now owned exclusively by zgil_settings_bridge_purchase + zgil_3way_match.
