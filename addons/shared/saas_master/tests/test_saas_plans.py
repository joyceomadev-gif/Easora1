# -*- coding: utf-8 -*-
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "saas_master")
class TestSaasPlans(TransactionCase):
    def test_01_all_tiers_and_zgil_modules_packaged(self):
        """F-B2 & F-M5: All 6 plans exist with expected ZGIL modules and no spreadsheet bloat."""
        Plan = self.env["saas.plan"]
        expected_codes = {
            "PLAN-COMMERCE",
            "PLAN-SERVICES",
            "PLAN-RETAIL",
            "PLAN-RETAIL-PLUS",
            "PLAN-FINANCE",
            "PLAN-WAREHOUSE",
        }
        plans = {p.code: p for p in Plan.search([("code", "in", list(expected_codes))])}
        self.assertEqual(set(plans.keys()), expected_codes)

        def _mods(code):
            return {m.strip() for m in (plans[code].module_names or "").split(",") if m.strip()}

        for code in expected_codes:
            mods = _mods(code)
            self.assertFalse(any(m.startswith("om_spreadsheet_account") for m in mods), f"{code} must exclude om_spreadsheet_account*")

        self.assertIn("zgil_reporting", _mods("PLAN-RETAIL"))
        self.assertIn("zgil_reporting", _mods("PLAN-RETAIL-PLUS"))
        self.assertIn("zgil_reporting", _mods("PLAN-FINANCE"))
        self.assertIn("zgil_asset_ext", _mods("PLAN-FINANCE"))
        self.assertNotIn("om_account_asset", _mods("PLAN-RETAIL"))
        self.assertTrue({"zgil_project_ext", "zgil_timesheet_ext", "helpdesk_mgmt", "web_timeline"}.issubset(_mods("PLAN-SERVICES")))
        self.assertTrue({"quality_control_oca", "quality_control_stock_oca", "stock_landed_costs"}.issubset(_mods("PLAN-WAREHOUSE")))

        all_packaged = set().union(*(_mods(c) for c in expected_codes))
        required_zgil = {
            "zgil_theme", "zgil_approval", "zgil_pos_ext", "zgil_finance_ext",
            "zgil_stock_ext", "zgil_purchase_ext", "zgil_sales_ext", "zgil_budget",
            "zgil_payment_order_approval", "zgil_reporting", "zgil_project_ext",
            "zgil_timesheet_ext", "zgil_asset_ext",
        }
        self.assertTrue(required_zgil.issubset(all_packaged))

        # F-B1 & F-B2: get_effective_module_list() must return the full plan list (not 4 catalog rows)
        finance_eff = set(plans["PLAN-FINANCE"].get_effective_module_list())
        expected_finance_zgil = {
            "zgil_theme", "zgil_approval", "zgil_pos_ext", "zgil_finance_ext",
            "zgil_stock_ext", "zgil_purchase_ext", "zgil_sales_ext", "zgil_budget",
            "zgil_payment_order_approval", "zgil_reporting", "zgil_asset_ext",
        }
        self.assertTrue(expected_finance_zgil.issubset(finance_eff))
        retail_eff = set(plans["PLAN-RETAIL"].get_effective_module_list())
        self.assertTrue({
            "zgil_theme", "zgil_approval", "zgil_pos_ext", "zgil_finance_ext",
            "zgil_stock_ext", "zgil_purchase_ext", "zgil_sales_ext", "zgil_reporting",
        }.issubset(retail_eff))
