# -*- coding: utf-8 -*-
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "zgil_asset_ext")
class TestZgilAssetExt(TransactionCase):
    def test_01_fa10_transfer_and_fa13_verification(self):
        """FA-10 & FA-13: Asset transfer logs location/dept history; physical verification ticks assets."""
        cat = self.env["account.asset.category"].create({
            "name": "IT Equipment",
            "journal_id": self.env["account.journal"].search([("company_id", "=", self.env.company.id)], limit=1).id,
            "account_asset_id": self.env["account.account"].search([("company_ids", "in", self.env.company.id)], limit=1).id,
            "account_depreciation_id": self.env["account.account"].search([("company_ids", "in", self.env.company.id)], limit=1).id,
            "account_depreciation_expense_id": self.env["account.account"].search([("company_ids", "in", self.env.company.id)], limit=1).id,
        })
        asset = self.env["account.asset.asset"].create({
            "name": "Server Rack 01",
            "category_id": cat.id,
            "value": 5000.0,
            "zgil_location": "HQ Server Room",
            "zgil_department": "IT",
        })
        asset.action_transfer("Lagos Branch", "Operations", "Moved to branch")
        self.assertEqual(asset.zgil_location, "Lagos Branch")
        self.assertEqual(len(asset.zgil_transfer_ids), 1)

        verif = self.env["zgil.asset.verification"].create({"name": "Q4 Asset Count"})
        verif.write({"line_ids": [(0, 0, {"asset_id": asset.id, "expected_location": asset.zgil_location, "verified": True})]})
        verif.action_complete()
        self.assertEqual(verif.state, "done")
