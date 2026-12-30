# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    module_zgil_stock_ext = fields.Boolean(string="Barcode Scanner & Warehouse Controls")
    module_quality_control_oca = fields.Boolean(string="Quality Control")
