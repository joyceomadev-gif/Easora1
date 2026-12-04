# -*- coding: utf-8 -*-
"""Review regression probe (review/sprint-6, round 3).

BUD-14 follow-up 2: the context-key bypass is closed, but the guard lives only
in write(). A requester can still self-approve the overrun flag in create().
"""
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "zgil_budget", "review")
class TestReviewCreateFlagBypass(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.picking_type = cls.env["stock.picking.type"].search(
            [("company_id", "=", cls.env.company.id), ("code", "=", "incoming")],
            limit=1,
        )
        cls.requester = cls.env["res.users"].create({
            "name": "Create Bypass Requester",
            "login": "review_create_requester",
            "email": "review_create_requester@zgil.test",
            "group_ids": [
                (5, 0, 0),
                (4, cls.env.ref("base.group_user").id),
                (4, cls.env.ref("purchase_request.group_purchase_request_user").id),
            ],
        })

    def test_02_approver_may_pre_set_overrun_flag(self):
        """Intentional: a creator who is in the approver group may set the flag."""
        approver_group = self.env.ref(
            "zgil_approval.group_approval_manager", raise_if_not_found=False
        )
        if not approver_group:
            self.skipTest("zgil_approval not installed")
        approver = self.env["res.users"].create({
            "name": "Create Bypass Budget Approver",
            "login": "review_create_budget_approver",
            "email": "review_create_budget_approver@zgil.test",
            "group_ids": [
                (5, 0, 0),
                (4, self.env.ref("base.group_user").id),
                (4, self.env.ref("purchase_request.group_purchase_request_user").id),
                (4, approver_group.id),
            ],
        })
        req = self.env["purchase.request"].with_user(approver).create({
            "requested_by": approver.id,
            "picking_type_id": self.picking_type.id,
            "zgil_budget_overrun_approved": True,
        })
        self.assertTrue(
            req.sudo().zgil_budget_overrun_approved,
            "An approver creating a request with the overrun flag must be allowed "
            "to set it (intentional behaviour).",
        )

    def test_01_create_cannot_pre_set_overrun_flag(self):
        try:
            req = self.env["purchase.request"].with_user(self.requester).create({
                "requested_by": self.requester.id,
                "picking_type_id": self.picking_type.id,
                "zgil_budget_overrun_approved": True,
            })
        except AccessError:
            return  # refused outright: secure
        self.assertFalse(
            req.sudo().zgil_budget_overrun_approved,
            "BUD-14 residual bypass: requester pre-set "
            "zgil_budget_overrun_approved in create()",
        )
