# -*- coding: utf-8 -*-
"""Review regression test (review/sprint-6).

BUD-14: the "approval" overrun policy must not be self-releasable by the
requester. The flag is guarded on the button only; this test asserts the flag is
also write-protected. Expected to FAIL until a write() guard is added.
"""
from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "zgil_budget", "review")
class TestReviewOverrunBypass(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.picking_type = cls.env["stock.picking.type"].search(
            [("company_id", "=", cls.company.id), ("code", "=", "incoming")], limit=1
        )
        cls.product = cls.env["product.product"].create({
            "name": "Budget Bypass Product",
            "type": "consu",
            "standard_price": 100.0,
        })
        cls.requester = cls.env["res.users"].create({
            "name": "Plain Requester",
            "login": "review_requester",
            "email": "review_requester@zgil.test",
            "group_ids": [Command.set([
                cls.env.ref("base.group_user").id,
                cls.env.ref("purchase_request.group_purchase_request_user").id,
            ])],
        })

    def test_01_requester_cannot_self_approve_budget_overrun(self):
        req = self.env["purchase.request"].create({
            "requested_by": self.requester.id,
            "picking_type_id": self.picking_type.id,
            "line_ids": [Command.create({
                "product_id": self.product.id,
                "product_qty": 20.0,
                "product_uom_id": self.product.uom_id.id,
            })],
        })
        with self.assertRaises(AccessError):
            req.with_user(self.requester).write({"zgil_budget_overrun_approved": True})
        self.assertFalse(
            req.sudo().zgil_budget_overrun_approved,
            "BUD-14 bypass: requester self-approved the budget overrun flag via plain write()",
        )
