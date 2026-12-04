# -*- coding: utf-8 -*-
"""Review regression probe (review/sprint-6, round 5).

INV-33 / RR-m2 follow-up: the post-upgrade change check is now gated on
`zgil_approval_snapshot_set`. That flag is an ordinary writable field on
stock.quant with no group restriction, so the requester can clear it (RPC) after
approval and then apply an inflated adjustment without re-approval. The snapshot
must not be client-writable, or the gate must not depend on a writable flag.
"""
from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "zgil_approval", "review")
class TestReviewSnapshotFlagReset(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.Model = cls.env["ir.model"]
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.company.id)], limit=1
        )
        cls.product = cls.env["product.product"].create({
            "name": "Snapshot Reset Product",
            "type": "consu",
            "is_storable": True,
            "standard_price": 100.0,
        })
        cls.requester = cls.env["res.users"].create({
            "name": "Snapshot Reset Requester",
            "login": "review_snapshot_requester",
            "email": "review_snapshot@zgil.test",
            "group_ids": [Command.set([
                cls.env.ref("base.group_user").id,
                cls.env.ref("stock.group_stock_user").id,
            ])],
        })
        cls.approver = cls.env["res.users"].create({
            "name": "Snapshot Reset Approver",
            "login": "review_snapshot_approver",
            "email": "review_snapshot_approver@zgil.test",
            "group_ids": [Command.set([
                cls.env.ref("zgil_approval.group_inventory_adjustment_approver").id,
                cls.env.ref("stock.group_stock_manager").id,
            ])],
        })
        cls.approver.allowed_warehouse_ids = [Command.set([cls.warehouse.id])]
        cls.requester.allowed_warehouse_ids = [Command.set([cls.warehouse.id])]
        cls.env["tier.definition"].create({
            "name": "Snapshot Reset Approval",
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

    def test_02_requester_cannot_rewrite_approved_values_to_match_inflation(self):
        quant = self.env["stock.quant"].create({
            "product_id": self.product.id,
            "location_id": self.warehouse.lot_stock_id.id,
            "inventory_quantity": 1.0,
        })
        quant.with_user(self.requester).request_validation()
        quant.with_user(self.approver).validate_tier()

        # Requester rewrites the snapshot to match the inflated quantity.
        quant.with_user(self.requester).write({
            "inventory_quantity": 1000.0,
            "zgil_approved_qty": 1000.0,
            "zgil_approved_diff_value": 100000.0,
        })
        with self.assertRaises(
            ValidationError,
            msg="INV-33 bypass: the requester rewrote zgil_approved_qty/"
                "zgil_approved_diff_value to match an inflated adjustment",
        ):
            quant.with_user(self.requester).action_apply_inventory()
        self.assertEqual(
            quant.quantity,
            0.0,
            "INV-33 bypass: applied %s units after rewriting the approved values"
            % quant.quantity,
        )

    def test_01_requester_cannot_clear_snapshot_flag_to_skip_recheck(self):
        quant = self.env["stock.quant"].create({
            "product_id": self.product.id,
            "location_id": self.warehouse.lot_stock_id.id,
            "inventory_quantity": 1.0,  # approved value 100.00
        })
        quant.with_user(self.requester).request_validation()
        quant.with_user(self.approver).validate_tier()
        self.assertTrue(quant.zgil_approval_snapshot_set)

        # Requester erases the snapshot marker and inflates the adjustment.
        quant.with_user(self.requester).write({
            "inventory_quantity": 1000.0,
            "zgil_approval_snapshot_set": False,
            "zgil_approved_qty": 0.0,
            "zgil_approved_diff_value": 0.0,
        })
        with self.assertRaises(
            ValidationError,
            msg="INV-33 bypass: the requester cleared zgil_approval_snapshot_set "
                "and applied an inflated adjustment without re-approval",
        ):
            quant.with_user(self.requester).action_apply_inventory()
        self.assertEqual(
            quant.quantity,
            0.0,
            "INV-33 bypass: applied %s units after clearing the snapshot flag"
            % quant.quantity,
        )
