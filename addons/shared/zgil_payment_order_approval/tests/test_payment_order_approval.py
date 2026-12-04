# -*- coding: utf-8 -*-
from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "zgil_payment_order_approval")
class TestPaymentOrderApproval(TransactionCase):
    def test_01_payment_order_tier_validation(self):
        """AP-10: account.payment.order requires tier approval when matching tier.definition exists."""
        company = self.env.company
        bank_journal = self.env["account.journal"].search(
            [("company_id", "=", company.id), ("type", "=", "bank")], limit=1
        )
        if not bank_journal:
            bank_journal = self.env["account.journal"].create({
                "name": "PO Bank", "code": "POBK", "type": "bank", "company_id": company.id,
            })
        pay_method_line = bank_journal.outbound_payment_method_line_ids[:1]
        mode = self.env["account.payment.mode"].create({
            "name": "Outbound EFT",
            "company_id": company.id,
            "bank_account_link": "fixed",
            "fixed_journal_id": bank_journal.id,
            "payment_method_id": pay_method_line.payment_method_id.id,
            "payment_type": "outbound",
        })
        partner = self.env["res.partner"].create({"name": "Pay Order Vendor", "supplier_rank": 1})
        order = self.env["account.payment.order"].create({
            "payment_mode_id": mode.id,
            "company_id": company.id,
            "payment_line_ids": [Command.create({
                "partner_id": partner.id,
                "amount_currency": 250.0,
                "currency_id": company.currency_id.id,
                "communication": "INV-TEST-01",
            })],
        })
        approver = self.env["res.users"].create({
            "name": "Payment Order Approver",
            "login": "po_tier_approver",
            "email": "po_tier@zgil.test",
            "company_ids": [Command.set([company.id])],
            "company_id": company.id,
            "group_ids": [Command.set([self.env.ref("zgil_approval.group_payment_approver").id])],
        })
        Model = self.env["ir.model"]
        self.env["tier.definition"].create({
            "name": "Payment Order Tier",
            "model_id": Model._get_id("account.payment.order"),
            "review_type": "group",
            "reviewer_group_id": self.env.ref("zgil_approval.group_payment_approver").id,
            "company_id": company.id,
        })
        with self.assertRaises(ValidationError):
            order.draft2open()
        order.request_validation()
        order.with_user(approver).validate_tier()
        self.assertEqual(order.validation_status, "validated")
        order.draft2open()
        self.assertEqual(order.state, "open")
