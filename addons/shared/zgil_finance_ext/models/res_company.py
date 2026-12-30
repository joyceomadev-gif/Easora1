# -*- coding: utf-8 -*-
from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"
    # 3-way matching is now owned exclusively by the standalone zgil_3way_match module.
