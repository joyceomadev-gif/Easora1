# -*- coding: utf-8 -*-
from odoo.exceptions import ValidationError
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
        cls.consumable_receive = cls.env["product.product"].create({
            "name": "3Way Received Policy Item",
            "type": "consu",
            "purchase_method": "receive",
            "list_price": 50.0,
            "standard_price": 40.0,
        })
        cls.bank_journal = cls.env["account.journal"].search(
            [("type", "=", "bank"), ("company_id", "=", cls.env.company.id)],
            limit=1,
        )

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
        bill.action_post()
        self.assertEqual(bill.state, "posted")

        # Payment registration is blocked while status is exception
        if self.bank_journal:
            wizard = (
                self.env["account.payment.register"]
                .with_context(active_model="account.move", active_ids=bill.ids)
                .create({"journal_id": self.bank_journal.id})
            )
            with self.assertRaises(ValidationError):
                wizard._create_payments()

        # Manual override works without manager-only restriction and allows payment
        bill.release_to_pay = "yes"
        self.assertTrue(bill.force_release_to_pay)
        self.assertEqual(bill.release_to_pay, "yes")
        if self.bank_journal:
            wizard = (
                self.env["account.payment.register"]
                .with_context(active_model="account.move", active_ids=bill.ids)
                .create({"journal_id": self.bank_journal.id})
            )
            payments = wizard._create_payments()
            self.assertTrue(payments)

    def test_receive_policy_overbilling_and_two_draft_bills(self):
        po = self.env["purchase.order"].create({
            "partner_id": self.vendor.id,
            "order_line": [(0, 0, {
                "product_id": self.consumable_receive.id,
                "product_qty": 5.0,
                "price_unit": 40.0,
            })],
        })
        po.button_confirm()
        po_line = po.order_line[0]
        # Nothing received yet -> billing 3 sets 'no'
        bill_over = self.env["account.move"].create({
            "move_type": "in_invoice",
            "partner_id": self.vendor.id,
            "invoice_line_ids": [(0, 0, {
                "product_id": self.consumable_receive.id,
                "quantity": 3.0,
                "price_unit": 40.0,
                "purchase_line_id": po_line.id,
            })],
        })
        self.assertEqual(bill_over.release_to_pay, "no")

        # Simulate receiving 5 units; two draft bills of 3 each = 6 cumulative > 5 -> both 'no'
        bill_over.button_cancel()
        po_line.qty_received = 5.0
        bill_a = self.env["account.move"].create({
            "move_type": "in_invoice",
            "partner_id": self.vendor.id,
            "invoice_line_ids": [(0, 0, {
                "product_id": self.consumable_receive.id,
                "quantity": 3.0,
                "price_unit": 40.0,
                "purchase_line_id": po_line.id,
            })],
        })
        self.assertEqual(bill_a.release_to_pay, "yes")
        bill_b = self.env["account.move"].create({
            "move_type": "in_invoice",
            "partner_id": self.vendor.id,
            "invoice_line_ids": [(0, 0, {
                "product_id": self.consumable_receive.id,
                "quantity": 3.0,
                "price_unit": 40.0,
                "purchase_line_id": po_line.id,
            })],
        })
        bill_a.invalidate_recordset(["release_to_pay"])
        self.assertEqual(bill_a.release_to_pay, "no")
        self.assertEqual(bill_b.release_to_pay, "no")

    def test_search_filters(self):
        po = self.env["purchase.order"].create({
            "partner_id": self.vendor.id,
            "order_line": [(0, 0, {
                "product_id": self.service_product.id,
                "product_qty": 1.0,
                "price_unit": 80.0,
            })],
        })
        po.button_confirm()
        draft_bill = self.env["account.move"].create({
            "move_type": "in_invoice",
            "partner_id": self.vendor.id,
            "invoice_line_ids": [(0, 0, {
                "product_id": self.service_product.id,
                "quantity": 1.0,
                "price_unit": 80.0,
                "purchase_line_id": po.order_line[0].id,
            })],
        })
        exc_bill = self.env["account.move"].create({
            "move_type": "in_invoice",
            "partner_id": self.vendor.id,
            "invoice_line_ids": [(0, 0, {
                "product_id": self.service_product.id,
                "quantity": 1.0,
                "price_unit": 99.0,
                "purchase_line_id": po.order_line[0].id,
            })],
        })
        exc_bill.action_post()

        to_validate = self.env["account.move"].search([
            ("move_type", "in", ("in_invoice", "in_refund")),
            ("state", "=", "draft"),
            ("id", "in", (draft_bill | exc_bill).ids),
        ])
        self.assertEqual(to_validate, draft_bill)

        to_pay = self.env["account.move"].search([
            ("move_type", "in", ("in_invoice", "in_refund")),
            ("state", "=", "posted"),
            ("release_to_pay", "=", "yes"),
            ("id", "in", (draft_bill | exc_bill).ids),
        ])
        self.assertFalse(to_pay)

        in_exception = self.env["account.move"].search([
            ("move_type", "in", ("in_invoice", "in_refund")),
            ("release_to_pay", "in", ("no", "exception")),
            ("id", "in", (draft_bill | exc_bill).ids),
        ])
        self.assertEqual(in_exception, exc_bill)
