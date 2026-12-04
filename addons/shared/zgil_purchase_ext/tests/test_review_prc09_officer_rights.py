# -*- coding: utf-8 -*-
"""Round-2 review probes: PRC-09 lock and procurement flow as a purchase officer."""
from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "zgil_purchase_ext", "review")
class TestReviewPrc09OfficerRights(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.officer = cls.env["res.users"].create({
            "name": "PRC-09 Review Officer",
            "login": "prc09_review_officer",
            "group_ids": [(6, 0, [
                cls.env.ref("base.group_user").id,
                cls.env.ref("purchase.group_purchase_user").id,
            ])],
        })
        cls.vendor = cls.env["res.partner"].create(
            {"name": "PRC-09 Officer Vendor", "supplier_rank": 1}
        )
        cls.product = cls.env["product.product"].create(
            {"name": "PRC-09 Officer Item", "type": "consu", "standard_price": 100.0}
        )
        cls.picking_type = cls.env["stock.picking.type"].search(
            [("code", "=", "incoming"),
             ("warehouse_id.company_id", "=", cls.env.company.id)],
            limit=1,
        )

    def _po_as(self, user, confirm):
        order = self.env["purchase.order"].with_user(user).create({
            "partner_id": self.vendor.id,
            "company_id": self.env.company.id,
            "picking_type_id": self.picking_type.id,
            "order_line": [Command.create({
                "product_id": self.product.id,
                "product_qty": 1.0,
                "price_unit": 100.0,
            })],
        })
        if confirm:
            order.button_confirm()
        return order

    def test_01_purchase_officer_can_confirm_po(self):
        """A plain purchase officer must be able to confirm a PO.

        With zgil_budget installed this raises AccessError on
        crossovered.budget.lines: the overrun guard searches budget lines in the
        caller's env instead of a privileged one.
        """
        order = self._po_as(self.officer, confirm=False)
        order.with_user(self.officer).button_confirm()
        self.assertEqual(order.state, "purchase")

    def test_02_officer_cannot_bypass_lock_but_revision_opens_it(self):
        """The lock holds for a non-superuser, and a revision still unlocks it."""
        order = self._po_as(self.env.user, confirm=True)
        line = order.order_line

        with self.assertRaises(Exception):
            line.with_user(self.officer).with_context(
                zgil_revision_unlock=True
            ).write({"price_unit": 1000.0})
        with self.assertRaises(Exception):
            self.env["purchase.order.line"].with_user(self.officer).create({
                "order_id": order.id,
                "product_id": self.product.id,
                "product_qty": 50.0,
                "price_unit": 100.0,
            })
        self.assertAlmostEqual(order.amount_untaxed, 100.0, places=2)

        order.with_user(self.officer).action_create_revision()
        self.assertEqual(order.state, "draft")
        line.with_user(self.officer).write({"price_unit": 120.0})
        self.assertAlmostEqual(order.amount_untaxed, 120.0, places=2)
