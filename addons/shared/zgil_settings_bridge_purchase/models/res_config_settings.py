# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    module_zgil_3way_match = fields.Boolean(string="3-way matching (Release to Pay)")
