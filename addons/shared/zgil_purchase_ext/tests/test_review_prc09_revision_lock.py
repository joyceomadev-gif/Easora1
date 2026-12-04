# -*- coding: utf-8 -*-
"""Review probes for PRC-09 (confirmed PO revision lock)."""
from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "zgil_purchase_ext", "review")
class TestReviewPrc09RevisionLock(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendor = cls.env["res.partner"].create(
            {"name": "PRC-09 Review Vendor", "supplier_rank": 1}
        )
        cls.product = cls.env["product.product"].create(
            {"name": "PRC-09 Review Item", "type": "consu", "standard_price": 100.0}
        )

    def _confirmed_po(self):
        po = self.env["purchase.order"].create({
            "partner_id": self.vendor.id,
            "company_id": self.env.company.id,
            "order_line": [Command.create({
                "product_id": self.product.id,
                "product_qty": 1.0,
                "price_unit": 100.0,
            })],
        })
        po.button_confirm()
        self.assertEqual(po.state, "purchase")
        return po

    def test_01_baseline_direct_price_write_is_blocked(self):
        """Control: a plain write of price_unit on a confirmed PO must be refused."""
        po = self._confirmed_po()
        with self.assertRaises(Exception):
            po.order_line.write({"price_unit": 1000.0})

    def test_02_context_unlock_key_must_not_release_the_lock(self):
        """PRC-09: the internal unlock key must not be honour-able from client context."""
        po = self._confirmed_po()
        with self.assertRaises(Exception):
            po.order_line.with_context(zgil_revision_unlock=True).write({"price_unit": 1000.0})
        self.assertAlmostEqual(po.amount_untaxed, 100.0, places=2)

    def test_03_new_line_on_confirmed_po_must_require_revision(self):
        """PRC-09: adding a line changes the committed amount, so it needs a revision."""
        po = self._confirmed_po()
        with self.assertRaises(Exception):
            po.order_line.create({
                "order_id": po.id,
                "product_id": self.product.id,
                "product_qty": 50.0,
                "price_unit": 100.0,
            })
        self.assertAlmostEqual(po.amount_untaxed, 100.0, places=2)
