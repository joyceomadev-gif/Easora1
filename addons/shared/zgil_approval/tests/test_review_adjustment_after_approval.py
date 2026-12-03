# -*- coding: utf-8 -*-
"""Review regression test (review/sprint-6).

INV-33: tier approval of an inventory adjustment must bind to the approved
value. Approving a small adjustment and then inflating the quantity before
applying must not be possible. Expected to FAIL until the applied value is
re-checked against the approved value.
"""
from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "zgil_approval", "review")
class TestReviewAdjustmentAfterApproval(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.Model = cls.env["ir.model"]
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.company.id)], limit=1
        )
        cls.product = cls.env["product.product"].create({
            "name": "Adjustment Escalation Product",
            "type": "consu",
            "is_storable": True,
            "standard_price": 100.0,
        })
        cls.requester = cls.env["res.users"].create({
            "name": "Adjustment Requester",
            "login": "review_adj_requester",
            "email": "review_adj@zgil.test",
            "group_ids": [Command.set([
                cls.env.ref("base.group_user").id,
                cls.env.ref("stock.group_stock_user").id,
            ])],
        })
        cls.approver = cls.env["res.users"].create({
            "name": "Adjustment Approver",
            "login": "review_adj_approver",
            "email": "review_adj_approver@zgil.test",
            "group_ids": [Command.set([
                cls.env.ref("zgil_approval.group_inventory_adjustment_approver").id,
                cls.env.ref("stock.group_stock_manager").id,
            ])],
        })
        cls.approver.allowed_warehouse_ids = [Command.set([cls.warehouse.id])]
        cls.requester.allowed_warehouse_ids = [Command.set([cls.warehouse.id])]
        cls.env["tier.definition"].create({
            "name": "Review Adjustment Approval",
            "model_id": cls.Model._get_id("stock.quant"),
            "review_type": "group",
            "reviewer_group_id": cls.env.ref(
                "zgil_approval.group_inventory_adjustment_approver"
            ).id,
            "company_id": cls.company.id,
        })
        cls.env["ir.config_parameter"].sudo().set_param(
            "zgil_approval.inventory_adjustment_threshold", "0.0"
        )

    def test_01_cannot_inflate_adjustment_after_approval(self):
        quant = self.env["stock.quant"].create({
            "product_id": self.product.id,
            "location_id": self.warehouse.lot_stock_id.id,
            "inventory_quantity": 1.0,  # approved value = 100.00
        })
        with self.assertRaises(ValidationError):
            quant.action_apply_inventory()  # blocked before approval

        # request + approve at 1 unit (100.00)
        quant.with_user(self.requester).request_validation()
        quant.with_user(self.approver).validate_tier()

        # escalate to 1,000 units (100,000.00) after approval -> must be rejected
        quant.write({"inventory_quantity": 1000.0})
        with self.assertRaises(ValidationError):
            quant.action_apply_inventory()
        self.assertEqual(
            quant.quantity, 0.0,
            "INV-33 bypass: approved 1-unit adjustment applied as %s units after approval"
            % quant.quantity,
        )
