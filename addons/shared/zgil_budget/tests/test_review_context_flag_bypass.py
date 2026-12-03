# -*- coding: utf-8 -*-
"""Review regression probe (review/sprint-6, round 2).

BUD-14 follow-up: the write() guard trusts the context key
``zgil_allow_overrun_approval``. RPC callers control ``context``, so a requester
can self-approve the budget overrun flag. Secure expectation asserted here.
"""
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "zgil_budget", "review")
class TestReviewContextFlagBypass(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.picking_type = cls.env["stock.picking.type"].search(
            [("company_id", "=", cls.env.company.id), ("code", "=", "incoming")],
            limit=1,
        )
        cls.requester = cls.env["res.users"].create({
            "name": "Context Bypass Requester",
            "login": "review_ctx_requester",
            "email": "review_ctx_requester@zgil.test",
            "group_ids": [
                (5, 0, 0),
                (4, cls.env.ref("base.group_user").id),
                (4, cls.env.ref("purchase_request.group_purchase_request_user").id),
            ],
        })

    def test_01_context_flag_does_not_bypass_overrun_guard(self):
        req = self.env["purchase.request"].create({
            "requested_by": self.requester.id,
            "picking_type_id": self.picking_type.id,
        })
        with self.assertRaises(AccessError):
            req.with_user(self.requester).with_context(
                zgil_allow_overrun_approval=True
            ).write({"zgil_budget_overrun_approved": True})
        self.assertFalse(
            req.sudo().zgil_budget_overrun_approved,
            "BUD-14 residual bypass: caller-supplied context "
            "zgil_allow_overrun_approval self-approved the overrun flag",
        )
