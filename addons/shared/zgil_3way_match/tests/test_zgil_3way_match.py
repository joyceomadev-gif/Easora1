# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase


class TestZgil3WayMatch(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendor = cls.env["res.partner"].create({"name": "3Way Test Vendor"})
        cls.service_product = cls.env["product.product"].create({
            "name": "3Way Service",
            "type": "service",
            "purchase_method": "purchase",
            "list_price": 100.0,
            "standard_price": 80.0,
        })

    def test_service_line_ordered_policy_and_manual_override(self):
        po = self.env["purchase.order"].create({
            "partner_id": self.vendor.id,
            "order_line": [(0, 0, {
                "product_id": self.service_product.id,
                "product_qty": 2.0,
                "price_unit": 80.0,
            })],
        })
        po.button_confirm()
        bill = self.env["account.move"].create({
            "move_type": "in_invoice",
            "partner_id": self.vendor.id,
            "invoice_line_ids": [(0, 0, {
                "product_id": self.service_product.id,
                "quantity": 2.0,
                "price_unit": 80.0,
                "purchase_line_id": po.order_line[0].id,
            })],
        })
        self.assertEqual(bill.release_to_pay, "yes")
        self.assertEqual(bill.invoice_line_ids[0].can_be_paid, "yes")

        # Price mismatch sets exception (bill posting is never blocked)
        bill.invoice_line_ids[0].price_unit = 95.0
        self.assertEqual(bill.invoice_line_ids[0].can_be_paid, "exception")
        self.assertEqual(bill.release_to_pay, "exception")

        # Manual override works without manager-only restriction
        bill.release_to_pay = "yes"
        self.assertTrue(bill.force_release_to_pay)
        self.assertEqual(bill.release_to_pay, "yes")
        bill.action_post()
        self.assertEqual(bill.state, "posted")
