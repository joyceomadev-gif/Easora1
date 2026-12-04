# -*- coding: utf-8 -*-
from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install", "zgil_approval")
class TestZgilApproval(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.Model = cls.env["ir.model"]

        # Create independent SoD users (PRL-08 / DR-09)
        cls.requester_user = cls.env["res.users"].create({
            "name": "ZGIL Requester",
            "login": "zgil_requester",
            "email": "requester@zgil.test",
            "group_ids": [Command.set([
                cls.env.ref("base.group_user").id,
                cls.env.ref("stock.group_stock_user").id,
                cls.env.ref("account.group_account_user").id,
                cls.env.ref("purchase_request.group_purchase_request_user").id,
            ])],
        })
        cls.transfer_approver = cls.env["res.users"].create({
            "name": "Transfer Approver",
            "login": "zgil_transfer_approver",
            "email": "transfer_approver@zgil.test",
            "group_ids": [Command.set([
                cls.env.ref("zgil_approval.group_internal_transfer_approver").id,
                cls.env.ref("stock.group_stock_user").id,
            ])],
        })
        cls.adj_approver = cls.env["res.users"].create({
            "name": "Adjustment Approver",
            "login": "zgil_adj_approver",
            "email": "adj_approver@zgil.test",
            "group_ids": [Command.set([
                cls.env.ref("zgil_approval.group_inventory_adjustment_approver").id,
                cls.env.ref("stock.group_stock_manager").id,
            ])],
        })
        cls.payment_approver = cls.env["res.users"].create({
            "name": "Payment Approver",
            "login": "zgil_payment_approver",
            "email": "payment_approver@zgil.test",
            "group_ids": [Command.set([
                cls.env.ref("zgil_approval.group_payment_approver").id,
                cls.env.ref("account.group_account_user").id,
            ])],
        })
        cls.req_approver = cls.env["res.users"].create({
            "name": "Requisition Approver",
            "login": "zgil_req_approver",
            "email": "req_approver@zgil.test",
            "group_ids": [Command.set([
                cls.env.ref("zgil_approval.group_requisition_approver").id,
                cls.env.ref("purchase_request.group_purchase_request_manager").id,
            ])],
        })

        # Warehouse & locations
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.company.id)], limit=1
        )
        if "allowed_warehouse_ids" in cls.env["res.users"]._fields:
            for u in (cls.requester_user, cls.transfer_approver, cls.adj_approver):
                u.allowed_warehouse_ids = [Command.set([cls.warehouse.id])]
        cls.loc_stock = cls.warehouse.lot_stock_id
        cls.loc_sub = cls.env["stock.location"].create({
            "name": "Branch Shelf",
            "usage": "internal",
            "location_id": cls.warehouse.view_location_id.id,
        })
        cls.supplier_loc = cls.env.ref("stock.stock_location_suppliers")

        cls.internal_picking_type = cls.warehouse.int_type_id
        cls.in_picking_type = cls.warehouse.in_type_id

        cls.product = cls.env["product.product"].create({
            "name": "Approval Test Item",
            "type": "consu",
            "is_storable": True,
            "standard_price": 100.0,
            "list_price": 150.0,
        })
        cls.partner = cls.env["res.partner"].create({
            "name": "Approval Test Partner",
        })

        # Ensure a bank journal exists for payment tests
        cls.bank_journal = cls.env["account.journal"].search(
            [("company_id", "=", cls.company.id), ("type", "=", "bank")], limit=1
        )
        if not cls.bank_journal:
            cls.bank_journal = cls.env["account.journal"].create({
                "name": "Test Bank",
                "code": "TBNK",
                "type": "bank",
                "company_id": cls.company.id,
            })

    def _create_internal_picking(self, qty=2.0):
        self.env["stock.quant"]._update_available_quantity(self.product, self.loc_stock, qty)
        picking = self.env["stock.picking"].create({
            "picking_type_id": self.internal_picking_type.id,
            "location_id": self.loc_stock.id,
            "location_dest_id": self.loc_sub.id,
            "move_ids": [Command.create({
                "product_id": self.product.id,
                "product_uom_qty": qty,
                "product_uom": self.product.uom_id.id,
                "location_id": self.loc_stock.id,
                "location_dest_id": self.loc_sub.id,
            })],
        })
        picking.action_confirm()
        picking.action_assign()
        for move in picking.move_ids:
            move.quantity = qty
            move.picked = True
        return picking

    def test_01_internal_transfer_approval_and_receipt_bypass(self):
        """INV-16: Internal transfers require tier approval; receipts are unaffected."""
        self.env["tier.definition"].create({
            "name": "Internal Transfer Approval",
            "model_id": self.Model._get_id("stock.picking"),
            "review_type": "group",
            "reviewer_group_id": self.env.ref("zgil_approval.group_internal_transfer_approver").id,
            "company_id": self.company.id,
        })

        picking = self._create_internal_picking(qty=3.0)
        self.assertTrue(picking.need_validation)

        with self.assertRaises(ValidationError):
            picking.button_validate()

        picking.with_user(self.requester_user).request_validation()
        self.assertEqual(picking.validation_status, "waiting")

        with self.assertRaises(ValidationError):
            picking.button_validate()

        picking.with_user(self.transfer_approver).validate_tier()
        self.assertEqual(picking.validation_status, "validated")

        picking.button_validate()
        self.assertEqual(picking.state, "done")

        # Incoming receipt should NOT be gated even with a stock.picking tier.definition
        receipt = self.env["stock.picking"].create({
            "picking_type_id": self.in_picking_type.id,
            "location_id": self.supplier_loc.id,
            "location_dest_id": self.loc_stock.id,
            "move_ids": [Command.create({
                "product_id": self.product.id,
                "product_uom_qty": 4.0,
                "product_uom": self.product.uom_id.id,
                "location_id": self.supplier_loc.id,
                "location_dest_id": self.loc_stock.id,
            })],
        })
        receipt.action_confirm()
        for move in receipt.move_ids:
            move.quantity = 4.0
            move.picked = True
        self.assertFalse(receipt.need_validation)
        receipt.button_validate()
        self.assertEqual(receipt.state, "done")

    def test_02_inventory_adjustment_threshold(self):
        """INV-33: Quant adjustment gated when |diff_qty * standard_price| >= threshold."""
        self.env["tier.definition"].create({
            "name": "Inventory Adjustment Approval",
            "model_id": self.Model._get_id("stock.quant"),
            "review_type": "group",
            "reviewer_group_id": self.env.ref("zgil_approval.group_inventory_adjustment_approver").id,
            "company_id": self.company.id,
        })

        # Threshold = 0.0 -> all adjustments require approval
        self.env["ir.config_parameter"].sudo().set_param(
            "zgil_approval.inventory_adjustment_threshold", "0.0"
        )
        quant = self.env["stock.quant"].create({
            "product_id": self.product.id,
            "location_id": self.loc_stock.id,
            "inventory_quantity": 5.0,
        })
        self.assertEqual(quant.inventory_diff_value, 500.0)
        with self.assertRaises(ValidationError):
            quant.action_apply_inventory()

        quant.with_user(self.requester_user).request_validation()
        quant.with_user(self.adj_approver).validate_tier()
        self.assertEqual(quant.validation_status, "validated")
        quant.action_apply_inventory()
        self.assertEqual(quant.quantity, 5.0)

        # Threshold = 1000.0 -> 500.0 diff_value is below threshold and applies directly
        self.env["ir.config_parameter"].sudo().set_param(
            "zgil_approval.inventory_adjustment_threshold", "1000.0"
        )
        quant2 = self.env["stock.quant"].create({
            "product_id": self.product.id,
            "location_id": self.loc_sub.id,
            "inventory_quantity": 5.0,
        })
        self.assertEqual(quant2.inventory_diff_value, 500.0)
        quant2.action_apply_inventory()
        self.assertEqual(quant2.quantity, 5.0)

    def test_03_outgoing_payment_approval(self):
        """AP-10: Outbound payments blocked in draft until tier-validated; inbound unaffected."""
        self.env["tier.definition"].create({
            "name": "Outbound Payment Approval",
            "model_id": self.Model._get_id("account.payment"),
            "review_type": "group",
            "reviewer_group_id": self.env.ref("zgil_approval.group_payment_approver").id,
            "definition_domain": "[('payment_type', '=', 'outbound')]",
            "company_id": self.company.id,
        })

        outbound = self.env["account.payment"].create({
            "payment_type": "outbound",
            "partner_type": "supplier",
            "partner_id": self.partner.id,
            "amount": 250.0,
            "journal_id": self.bank_journal.id,
        })
        self.assertTrue(outbound.need_validation)
        with self.assertRaises(ValidationError):
            outbound.action_post()

        outbound.with_user(self.requester_user).request_validation()
        outbound.with_user(self.payment_approver).validate_tier()
        self.assertEqual(outbound.validation_status, "validated")
        outbound.action_post()
        self.assertIn(outbound.state, ("in_process", "paid"))

        inbound = self.env["account.payment"].create({
            "payment_type": "inbound",
            "partner_type": "customer",
            "partner_id": self.partner.id,
            "amount": 300.0,
            "journal_id": self.bank_journal.id,
        })
        self.assertFalse(inbound.need_validation)
        inbound.action_post()
        self.assertIn(inbound.state, ("in_process", "paid"))

    def test_04_purchase_request_approval(self):
        """PRC-02: Purchase requisition button_approved() gated until tier-validated."""
        self.env["tier.definition"].create({
            "name": "Requisition Approval",
            "model_id": self.Model._get_id("purchase.request"),
            "review_type": "group",
            "reviewer_group_id": self.env.ref("zgil_approval.group_requisition_approver").id,
            "company_id": self.company.id,
        })

        req = self.env["purchase.request"].create({
            "requested_by": self.requester_user.id,
            "picking_type_id": self.in_picking_type.id,
            "line_ids": [Command.create({
                "product_id": self.product.id,
                "product_qty": 2.0,
                "product_uom_id": self.product.uom_id.id,
            })],
        })
        req.button_to_approve()
        self.assertEqual(req.state, "to_approve")
        self.assertTrue(req.need_validation)

        with self.assertRaises(ValidationError):
            req.button_approved()

        req.with_user(self.requester_user).request_validation()
        req.with_user(self.req_approver).validate_tier()
        self.assertEqual(req.validation_status, "validated")
        req.button_approved()
        self.assertEqual(req.state, "approved")

    def test_05_bypass_sudo_batch_sod_and_authorization_history(self):
        """PRL-08, DR-06, DR-09: Verify sudo/batch cannot bypass, SoD groups are isolated, and history is read-only."""
        self.env["tier.definition"].create({
            "name": "Internal Transfer Bypass Guard",
            "model_id": self.Model._get_id("stock.picking"),
            "review_type": "group",
            "reviewer_group_id": self.env.ref("zgil_approval.group_internal_transfer_approver").id,
            "company_id": self.company.id,
        })

        p1 = self._create_internal_picking(qty=1.0)
        p2 = self._create_internal_picking(qty=1.0)

        # sudo() must NOT bypass button_validate() or direct state write
        with self.assertRaises(ValidationError):
            p1.sudo().button_validate()
        with self.assertRaises(ValidationError):
            p1.sudo().write({"state": "done"})

        # Batch validation where one picking is approved and one is not must still block
        p1.with_user(self.requester_user).request_validation()
        p1.with_user(self.transfer_approver).validate_tier()
        with self.assertRaises(ValidationError):
            (p1 | p2).button_validate()

        # Verify SoD group separation (DR-09)
        self.assertFalse(self.transfer_approver.has_group("zgil_approval.group_payment_approver"))
        self.assertFalse(self.payment_approver.has_group("zgil_approval.group_requisition_approver"))

        # Verify Authorization History view & action enforce read-only (DR-06)
        hist_view = self.env.ref("zgil_approval.view_zgil_authorization_history_list")
        self.assertIn('create="0"', hist_view.arch_db)
        self.assertIn('edit="0"', hist_view.arch_db)
        self.assertIn('delete="0"', hist_view.arch_db)

        hist_action = self.env.ref("zgil_approval.action_zgil_authorization_history")
        self.assertIn("'create': False", hist_action.context)
        self.assertIn("'edit': False", hist_action.context)
        self.assertIn("'delete': False", hist_action.context)

        # Approved tier.review record is logged in tier.review
        reviews = self.env["tier.review"].search([
            ("model", "=", "stock.picking"),
            ("res_id", "=", p1.id),
            ("status", "=", "approved"),
        ])
        self.assertEqual(len(reviews), 1)
        self.assertEqual(reviews.done_by, self.transfer_approver)
