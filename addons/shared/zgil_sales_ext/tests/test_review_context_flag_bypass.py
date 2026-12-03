# -*- coding: utf-8 -*-
"""Review regression probe (review/sprint-6, round 2).

AR-04 follow-up: the write() guard added for the credit-limit override trusts
the context key ``zgil_allow_credit_override``. RPC callers control ``context``,
so any salesperson can pass it and land the override. This probe asserts the
server rejects that, i.e. the guard must not be keyed on caller-supplied context.
"""
from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "zgil_sales_ext", "review")
class TestReviewContextFlagBypass(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create({
            "name": "Context Bypass Customer",
            "credit_limit": 100.0,
            "customer_rank": 1,
        })
        cls.sales_user = cls.env["res.users"].create({
            "name": "Context Bypass Salesperson",
            "login": "review_ctx_sales_user",
            "email": "review_ctx_sales@zgil.test",
            "group_ids": [Command.set([
                cls.env.ref("base.group_user").id,
                cls.env.ref("sales_team.group_sale_salesman").id,
                cls.env.ref("account.group_account_invoice").id,
            ])],
        })

    def test_01_context_flag_does_not_bypass_credit_override_guard(self):
        order = self.env["sale.order"].with_user(self.sales_user).create({
            "partner_id": self.partner.id,
        })
        with self.assertRaises(AccessError):
            order.with_user(self.sales_user).with_context(
                zgil_allow_credit_override=True
            ).write({"zgil_credit_override": True})
        self.assertFalse(
            order.sudo().zgil_credit_override,
            "AR-04 residual bypass: caller-supplied context "
            "zgil_allow_credit_override unlocked zgil_credit_override",
        )
