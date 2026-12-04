# -*- coding: utf-8 -*-
"""Review regression probe (review/sprint-6, round 4).

AP-02 / RR-M7: the hold must also stop an *unlinked* manual supplier payment —
one with no reconciled bill, no invoice and no zgil_purchase_id — when the
partner still has a posted bill on 3-way-match hold. The developer's own test
links zgil_purchase_id, which exercises a different branch.
"""
from odoo import Command, fields
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "zgil_finance_ext", "review")
class TestReviewUnlinkedPaymentHold(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendor = cls.env["res.partner"].create({
            "name": "Unlinked Hold Vendor",
            "supplier_rank": 1,
        })
        cls.expense_acc = cls.env["account.account"].search([
            ("company_ids", "in", cls.env.company.id),
            ("account_type", "=", "expense"),
        ], limit=1)
        cls.purchase_journal = cls.env["account.journal"].search([
            ("company_id", "=", cls.env.company.id),
            ("type", "=", "purchase"),
        ], limit=1)
        cls.bank_journal = cls.env["account.journal"].search([
            ("company_id", "=", cls.env.company.id),
            ("type", "=", "bank"),
        ], limit=1)

    def test_01_unlinked_payment_blocked_by_partner_hold(self):
        bill = self.env["account.move"].create({
            "move_type": "in_invoice",
            "partner_id": self.vendor.id,
            "journal_id": self.purchase_journal.id,
            "invoice_date": fields.Date.today(),
            "invoice_line_ids": [Command.create({
                "name": "Held supply",
                "quantity": 1.0,
                "price_unit": 500.0,
                "account_id": self.expense_acc.id,
            })],
        })
        bill.action_post()
        bill.sudo().write({"zgil_payment_hold": True})

        payment = self.env["account.payment"].create({
            "payment_type": "outbound",
            "partner_type": "supplier",
            "partner_id": self.vendor.id,
            "amount": 500.0,
            "journal_id": self.bank_journal.id,
            "memo": "UNLINKED-MANUAL-1",
        })
        self.assertFalse(payment.reconciled_bill_ids)
        self.assertFalse(payment.invoice_ids)
        self.assertFalse(payment.zgil_purchase_id)

        with self.assertRaises(
            ValidationError,
            msg="AP-02 residual bypass: unlinked supplier payment posted while "
                "the partner has a bill on 3-way-match hold",
        ):
            payment.action_post()
