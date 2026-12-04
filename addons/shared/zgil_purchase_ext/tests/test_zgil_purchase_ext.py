# -*- coding: utf-8 -*-
from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "zgil_purchase_ext")
class TestZgilPurchaseExt(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.wh_main = cls.env["stock.warehouse"].search([("company_id", "=", cls.company.id)], limit=1)
        cls.wh_other = cls.env["stock.warehouse"].search([
            ("code", "=", "IKJ"),
            ("company_id", "=", cls.company.id),
        ], limit=1)
        if not cls.wh_other:
            cls.wh_other = cls.env["stock.warehouse"].create({
                "name": "Ikeja Depot",
                "code": "IKJ",
                "company_id": cls.company.id,
            })
        cls.product = cls.env["product.product"].create({
            "name": "Requisition Stock Item",
            "type": "consu",
            "is_storable": True,
        })

    def test_01_other_warehouse_stock_warning(self):
        """PRC-03: Warns when stock is available in another warehouse; clears when none."""
        req = self.env["purchase.request"].create({
            "picking_type_id": self.wh_main.in_type_id.id,
            "line_ids": [Command.create({
                "product_id": self.product.id,
                "product_qty": 10.0,
                "product_uom_id": self.product.uom_id.id,
            })],
        })
        line = req.line_ids[0]
        self.assertEqual(line.other_warehouse_stock_qty, 0.0)
        self.assertFalse(line.stock_warning_msg)

        # Add stock to wh_other
        self.env["stock.quant"]._update_available_quantity(self.product, self.wh_other.lot_stock_id, 15.0)
        self.env.invalidate_all()
        self.assertEqual(line.other_warehouse_stock_qty, 15.0)
        self.assertIn("IKJ", line.stock_warning_msg)
        self.assertIn("15.00", line.stock_warning_msg)

    def test_02_po_revision_lock_cancel_reason_and_scorecard(self):
        """PRC-07, PRC-09, PRC-10, PRC-12: PO revision lock, cancel reason, outstanding view, scorecard."""
        vendor = self.env["res.partner"].create({"name": "R2 Vendor", "supplier_rank": 1})
        product = self.env["product.product"].create({
            "name": "R2 Stockable Item",
            "type": "consu",
            "is_storable": True,
            "standard_price": 100.0,
        })
        po = self.env["purchase.order"].create({
            "partner_id": vendor.id,
            "company_id": self.company.id,
            "order_line": [Command.create({
                "product_id": product.id,
                "product_qty": 10.0,
                "price_unit": 100.0,
                "zgil_delivery_schedule_note": "5 now, 5 next week",
            })],
        })
        po.button_confirm()
        self.assertAlmostEqual(po.order_line[0].zgil_qty_outstanding, 10.0)

        # PRC-09: Direct qty/price edit on confirmed PO line blocked
        from odoo.exceptions import ValidationError
        with self.assertRaises(ValidationError):
            po.order_line[0].write({"product_qty": 12.0})
        with self.assertRaises(ValidationError):
            po.order_line[0].write({"price_unit": 120.0})

        # Unlock via revision -> increments revision, resets to draft, allows edit & re-confirm
        po.action_create_revision()
        self.assertEqual(po.zgil_revision, 1)
        self.assertEqual(po.state, "draft")
        po.order_line[0].write({"product_qty": 12.0})
        po.button_confirm()

        # PRC-10: Cancel without reason blocked
        with self.assertRaises(ValidationError):
            po.button_cancel()

        # Receive 4.0 units -> cancel blocked due to done receipt
        picking = po.picking_ids[0]
        for move in picking.move_ids:
            move.quantity = 4.0
            move.picked = True
        picking.with_context(skip_backorder=True).button_validate()
        po.zgil_cancel_reason = "Vendor delayed"
        with self.assertRaises(ValidationError):
            po.button_cancel()

        # PRC-07: Scorecard view returns supplier row
        self.env.flush_all()
        score = self.env["zgil.supplier.scorecard"].search([
            ("partner_id", "=", vendor.id),
            ("company_id", "=", self.company.id),
        ])
        self.assertTrue(score)
        self.assertEqual(score.total_orders, 1)
        self.assertEqual(score.total_deliveries, 1)

        # PRC-10: Fresh PO with cancel reason & no receipts/bills cancels cleanly
        po2 = self.env["purchase.order"].create({
            "partner_id": vendor.id,
            "company_id": self.company.id,
            "order_line": [Command.create({
                "product_id": product.id,
                "product_qty": 2.0,
                "price_unit": 100.0,
            })],
        })
        po2.button_confirm()
        po2.zgil_cancel_reason = "Duplicate order"
        po2.button_cancel()
        self.assertEqual(po2.state, "cancel")
