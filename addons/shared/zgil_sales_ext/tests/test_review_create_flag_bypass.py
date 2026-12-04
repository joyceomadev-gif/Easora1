# -*- coding: utf-8 -*-
"""Review regression probe (review/sprint-6, round 3).

AR-04 follow-up 2: the context-key bypass is closed, but the guard lives only in
write(). A salesperson can still land the override in create() because
readonly/default do not restrict supplied values there. Secure expectation:
create() with the flag set is refused (or silently ignored), so action_confirm()
still hits the credit-limit check.
"""
from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "zgil_sales_ext", "review")
class TestReviewCreateFlagBypass(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create({
            "name": "Create Bypass Customer",
            "credit_limit": 100.0,
            "customer_rank": 1,
        })
        cls.product = cls.env["product.product"].create({
            "name": "Create Bypass Product",
            "type": "consu",
            "list_price": 500.0,
        })
        cls.sales_user = cls.env["res.users"].create({
            "name": "Create Bypass Salesperson",
            "login": "review_create_sales_user",
            "email": "review_create_sales@zgil.test",
            "group_ids": [Command.set([
                cls.env.ref("base.group_user").id,
                cls.env.ref("sales_team.group_sale_salesman").id,
                cls.env.ref("account.group_account_invoice").id,
            ])],
        })

    def test_02_approver_may_pre_set_credit_override(self):
        """Intentional: a creator who is in the approver group may set the flag."""
        manager = self.env["res.users"].create({
            "name": "Create Bypass Sales Manager",
            "login": "review_create_sales_mgr",
            "email": "review_create_sales_mgr@zgil.test",
            "group_ids": [Command.set([
                self.env.ref("base.group_user").id,
                self.env.ref("sales_team.group_sale_manager").id,
                self.env.ref("account.group_account_invoice").id,
            ])],
        })
        order = self.env["sale.order"].with_user(manager).create({
            "partner_id": self.partner.id,
            "zgil_credit_override": True,
            "order_line": [Command.create({
                "product_id": self.product.id,
                "product_uom_qty": 3.0,
                "price_unit": 500.0,
            })],
        })
        self.assertTrue(
            order.zgil_credit_override,
            "An approver creating an order with the override flag must be allowed "
            "to set it (intentional behaviour).",
        )

    def test_01_create_cannot_pre_set_credit_override(self):
        try:
            order = self.env["sale.order"].with_user(self.sales_user).create({
                "partner_id": self.partner.id,
                "zgil_credit_override": True,
                "order_line": [Command.create({
                    "product_id": self.product.id,
                    "product_uom_qty": 3.0,
                    "price_unit": 500.0,
                })],
            })
        except AccessError:
            return  # refused outright: secure
        self.assertFalse(
            order.zgil_credit_override,
            "AR-04 residual bypass: salesperson pre-set zgil_credit_override in create()",
        )
        with self.assertRaises(ValidationError):
            order.with_user(self.sales_user).action_confirm()
