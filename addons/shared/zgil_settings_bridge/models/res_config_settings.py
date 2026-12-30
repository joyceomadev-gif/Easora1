# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    # Inventory
    module_zgil_stock_ext = fields.Boolean(string="Barcode Scanner & Warehouse Controls")
    module_quality_control_oca = fields.Boolean(string="Quality Control")

    # Accounting
    module_om_currency_rate_update = fields.Boolean(string="Automatic Currency Rates")
    module_om_account_bank_statement_import = fields.Boolean(string="Bank Statement Import")
    module_om_dynamic_reports = fields.Boolean(string="Dynamic Financial Reports")
    module_zgil_budget = fields.Boolean(string="Budget Management")
    module_zgil_batch_payment = fields.Boolean(string="Batch Payments")

    # Purchase
    module_zgil_3way_match = fields.Boolean(string="3-way matching (Release to Pay)")

    @api.onchange("module_zgil_budget")
    def _onchange_module_zgil_budget(self):
        if self.module_zgil_budget:
            self.group_analytic_accounting = True
