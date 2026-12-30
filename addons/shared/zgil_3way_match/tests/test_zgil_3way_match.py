# -*- coding: utf-8 -*-
from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase


class TestZgil3WayMatch(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendor = cls.env["res.partner"].create({"name": "3Way Test Vendor"})
        cls.ordered_product = cls.env["product.product"].create({
            "name": "3Way Ordered Service",
            "type": "service",
            "purchase_method": "purchase",
            "list_price": 100.0,
            "standard_price": 80.0,
        })
        cls.receive_product = cls.env["product.product"].create({
            "name": "3Way Receive Item",
            "type": "consu",
            "purchase_method": "receive",
            "list_price": 50.0,
            "standard_price": 40.0,
        })
        cls.bank_journal = cls.env["account.journal"].search(
            [("type", "=", "bank"), ("company_id", "=", cls.env.company.id)],
            limit=1,
        )

    def _make_bill(self, lines):
        return self.env["account.move"].create({
            "move_type": "in_invoice",
            "partner_id": self.vendor.id,
            "invoice_line_ids": [(0, 0, vals) for vals in lines],
        })

    def test_non_po_and_empty_and_mixed_lines(self):
        # No product lines -> 'no'
        empty_bill = self._make_bill([])
        self.assertEqual(empty_bill.release_to_pay, "no")

        # Non-PO line -> 'exception'
        non_po_bill = self._make_bill([{
            "product_id": self.ordered_product.id,
            "quantity": 1.0,
            "price_unit": 80.0,
        }])
        self.assertEqual(non_po_bill.release_to_pay, "exception")

        # Mixed lines (one yes, one no) -> 'exception'
        po = self.env["purchase.order"].create({
            "partner_id": self.vendor.id,
            "order_line": [
                (0, 0, {"product_id": self.ordered_product.id, "product_qty": 2.0, "price_unit": 80.0}),
                (0, 0, {"product_id": self.receive_product.id, "product_qty": 2.0, "price_unit": 40.0}),
            ],
        })
        po.button_confirm()
        mixed_bill = self._make_bill([
            {"product_id": self.ordered_product.id, "quantity": 2.0, "price_unit": 80.0, "purchase_line_id": po.order_line[0].id},
            {"product_id": self.receive_product.id, "quantity": 2.0, "price_unit": 40.0, "purchase_line_id": po.order_line[1].id},
        ])
        self.assertEqual(mixed_bill.invoice_line_ids[0].can_be_paid, "yes")
        self.assertEqual(mixed_bill.invoice_line_ids[1].can_be_paid, "no")
        self.assertEqual(mixed_bill.release_to_pay, "exception")

    def test_ordered_policy_scenarios(self):
        po = self.env["purchase.order"].create({
            "partner_id": self.vendor.id,
            "order_line": [(0, 0, {
                "product_id": self.ordered_product.id,
                "product_qty": 10.0,
                "price_unit": 80.0,
            })],
        })
        po.button_confirm()
        po_line = po.order_line[0]

        # Bill 5 -> yes
        b1 = self._make_bill([{"product_id": self.ordered_product.id, "quantity": 5.0, "price_unit": 80.0, "purchase_line_id": po_line.id}])
        self.assertEqual(b1.release_to_pay, "yes")

        # Bill 6 (total 11 > 10, partly over) -> exception
        b2 = self._make_bill([{"product_id": self.ordered_product.id, "quantity": 6.0, "price_unit": 80.0, "purchase_line_id": po_line.id}])
        self.assertEqual(b2.release_to_pay, "exception")

        # Cancel b1 & b2, then Bill 10 (yes) followed by Bill 10 (no — other bills cover all 10)
        (b1 | b2).button_cancel()
        b3 = self._make_bill([{"product_id": self.ordered_product.id, "quantity": 10.0, "price_unit": 80.0, "purchase_line_id": po_line.id}])
        self.assertEqual(b3.release_to_pay, "yes")
        b4 = self._make_bill([{"product_id": self.ordered_product.id, "quantity": 10.0, "price_unit": 80.0, "purchase_line_id": po_line.id}])
        self.assertEqual(b4.release_to_pay, "no")

    def test_receive_policy_scenarios(self):
        po = self.env["purchase.order"].create({
            "partner_id": self.vendor.id,
            "order_line": [(0, 0, {
                "product_id": self.receive_product.id,
                "product_qty": 10.0,
                "price_unit": 40.0,
            })],
        })
        po.button_confirm()
        po_line = po.order_line[0]

        # Received 0, bill 3 (within ordered 10) -> no
        b0 = self._make_bill([{"product_id": self.receive_product.id, "quantity": 3.0, "price_unit": 40.0, "purchase_line_id": po_line.id}])
        self.assertEqual(b0.release_to_pay, "no")
        b0.button_cancel()

        # Received 5, bill 3 -> yes; second bill 3 (total 6 > 5) -> exception
        po_line.qty_received = 5.0
        b1 = self._make_bill([{"product_id": self.receive_product.id, "quantity": 3.0, "price_unit": 40.0, "purchase_line_id": po_line.id}])
        self.assertEqual(b1.release_to_pay, "yes")
        b2 = self._make_bill([{"product_id": self.receive_product.id, "quantity": 3.0, "price_unit": 40.0, "purchase_line_id": po_line.id}])
        self.assertEqual(b2.release_to_pay, "exception")

    def test_price_exception_payment_block_and_manual_override(self):
        po = self.env["purchase.order"].create({
            "partner_id": self.vendor.id,
            "order_line": [(0, 0, {
                "product_id": self.ordered_product.id,
                "product_qty": 2.0,
                "price_unit": 80.0,
            })],
        })
        po.button_confirm()
        bill = self._make_bill([{"product_id": self.ordered_product.id, "quantity": 2.0, "price_unit": 95.0, "purchase_line_id": po.order_line[0].id}])
        self.assertEqual(bill.release_to_pay, "exception")
        bill.action_post()
        self.assertEqual(bill.state, "posted")

        if self.bank_journal:
            reg = self.env["account.payment.register"].with_context(
                active_model="account.move", active_ids=bill.ids
            ).create({"journal_id": self.bank_journal.id})
            with self.assertRaises(ValidationError):
                reg._create_payments()

        bill.release_to_pay_manual = "yes"
        self.assertTrue(bill.force_release_to_pay)
        self.assertEqual(bill.release_to_pay, "yes")
        if self.bank_journal:
            reg = self.env["account.payment.register"].with_context(
                active_model="account.move", active_ids=bill.ids
            ).create({"journal_id": self.bank_journal.id})
            payments = reg._create_payments()
            self.assertTrue(payments)
