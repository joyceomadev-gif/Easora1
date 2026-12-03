# -*- coding: utf-8 -*-
"""Review regression test (review/sprint-6).

AR-04 / POS-47: the credit-limit override must not be settable by an ordinary
sales user through a plain RPC write. This test encodes the secure expectation
and is expected to FAIL until the developer fixes the bypass.
"""
from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "zgil_sales_ext", "review")
class TestReviewCreditOverride(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.partner = cls.env["res.partner"].create({
            "name": "Credit Limit Customer",
            "credit_limit": 100.0,
            "customer_rank": 1,
        })
        cls.product = cls.env["product.product"].create({
            "name": "Credit Test Product",
            "type": "consu",
            "list_price": 500.0,
        })
        cls.sales_user = cls.env["res.users"].create({
            "name": "Plain Salesperson",
            "login": "review_sales_user",
            "email": "review_sales@zgil.test",
            "group_ids": [Command.set([
                cls.env.ref("base.group_user").id,
                cls.env.ref("sales_team.group_sale_salesman").id,
                # needed to read res.partner.credit_limit at all
                cls.env.ref("account.group_account_invoice").id,
            ])],
        })

    def test_01_salesperson_cannot_self_set_override_flag(self):
        # Owned by the salesperson so the personal sales-order rule lets them read it
        order = self.env["sale.order"].with_user(self.sales_user).create({
            "partner_id": self.partner.id,
            "order_line": [Command.create({
                "product_id": self.product.id,
                "product_uom_qty": 3.0,
                "price_unit": 500.0,
            })],
        })
        with self.assertRaises(ValidationError):
            order.with_user(self.sales_user).action_confirm()

        # A plain RPC write must not be able to flip the override flag
        with self.assertRaises(AccessError):
            order.with_user(self.sales_user).write({"zgil_credit_override": True})
        self.assertFalse(
            order.zgil_credit_override,
            "AR-04 bypass: salesperson set zgil_credit_override by plain write()",
        )
        with self.assertRaises(ValidationError):
            order.with_user(self.sales_user).action_confirm()
