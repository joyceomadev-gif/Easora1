# -*- coding: utf-8 -*-
"""Review regression probe (review/sprint-6, round 4).

BUD-14 follow-up 3: the create() guards on purchase.request / purchase.order
read only vals_list, so `default_zgil_budget_overrun_approved` in the context
still lands the flag for a plain requester / buyer.
"""
from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "zgil_budget", "review")
class TestReviewContextDefaultFlag(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.picking_type = cls.env["stock.picking.type"].search(
            [("company_id", "=", cls.env.company.id), ("code", "=", "incoming")],
            limit=1,
        )
        cls.requester = cls.env["res.users"].create({
            "name": "Ctx Default Requester",
            "login": "review_ctx_requester",
            "email": "review_ctx_requester@zgil.test",
            "group_ids": [
                (5, 0, 0),
                (4, cls.env.ref("base.group_user").id),
                (4, cls.env.ref("purchase_request.group_purchase_request_user").id),
            ],
        })
        cls.buyer = cls.env["res.users"].create({
            "name": "Ctx Default Buyer",
            "login": "review_ctx_buyer",
            "email": "review_ctx_buyer@zgil.test",
            "group_ids": [
                (5, 0, 0),
                (4, cls.env.ref("base.group_user").id),
                (4, cls.env.ref("purchase.group_purchase_user").id),
            ],
        })
        cls.product = cls.env["product.product"].create({
            "name": "Ctx Default Budget Product",
            "type": "consu",
            "standard_price": 100.0,
            "list_price": 120.0,
        })

    def test_01_context_default_cannot_approve_overrun_on_request(self):
        try:
            req = (
                self.env["purchase.request"]
                .with_user(self.requester)
                .with_context(default_zgil_budget_overrun_approved=True)
                .create({
                    "requested_by": self.requester.id,
                    "picking_type_id": self.picking_type.id,
                })
            )
        except AccessError:
            return  # refused outright: secure
        self.assertFalse(
            req.sudo().zgil_budget_overrun_approved,
            "BUD-14 residual bypass: requester set zgil_budget_overrun_approved "
            "via context default in purchase.request create()",
        )

    def test_02_context_default_cannot_approve_overrun_on_order(self):
        try:
            order = (
                self.env["purchase.order"]
                .with_user(self.buyer)
                .with_context(default_zgil_budget_overrun_approved=True)
                .create({
                    "partner_id": self.env["res.partner"].create({
                        "name": "Ctx Default Vendor",
                        "supplier_rank": 1,
                    }).id,
                    "picking_type_id": self.picking_type.id,
                    "order_line": [Command.create({
                        "product_id": self.product.id,
                        "product_qty": 2.0,
                        "price_unit": 120.0,
                    })],
                })
            )
        except AccessError:
            return  # refused outright: secure
        self.assertFalse(
            order.sudo().zgil_budget_overrun_approved,
            "BUD-14 residual bypass: buyer set zgil_budget_overrun_approved via "
            "context default in purchase.order create()",
        )
