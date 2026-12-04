# -*- coding: utf-8 -*-
"""Review regression probe (review/sprint-6, round 4).

AR-04 follow-up 3: RR-B3 added a create() guard, but it inspects only vals_list.
Odoo still applies `default_<field>` values from the context after create() has
decided, so a salesperson can land the override without ever putting the key in
vals. Secure expectation: the context default must not grant the flag either.
"""
from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "zgil_sales_ext", "review")
class TestReviewContextDefaultFlag(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create({
            "name": "Ctx Default Customer",
            "credit_limit": 100.0,
            "customer_rank": 1,
        })
        cls.product = cls.env["product.product"].create({
            "name": "Ctx Default Product",
            "type": "consu",
            "list_price": 500.0,
        })
        cls.sales_user = cls.env["res.users"].create({
            "name": "Ctx Default Salesperson",
            "login": "review_ctx_sales_user",
            "email": "review_ctx_sales@zgil.test",
            "group_ids": [Command.set([
                cls.env.ref("base.group_user").id,
                cls.env.ref("sales_team.group_sale_salesman").id,
                cls.env.ref("account.group_account_invoice").id,
            ])],
        })

    def test_01_context_default_cannot_grant_credit_override(self):
        try:
            order = (
                self.env["sale.order"]
                .with_user(self.sales_user)
                .with_context(default_zgil_credit_override=True)
                .create({
                    "partner_id": self.partner.id,
                    "order_line": [Command.create({
                        "product_id": self.product.id,
                        "product_uom_qty": 3.0,
                        "price_unit": 500.0,
                    })],
                })
            )
        except AccessError:
            return  # refused outright: secure
        self.assertFalse(
            order.zgil_credit_override,
            "AR-04 residual bypass: salesperson set zgil_credit_override via "
            "context default (default_zgil_credit_override) in create()",
        )
        with self.assertRaises(ValidationError):
            order.with_user(self.sales_user).action_confirm()
