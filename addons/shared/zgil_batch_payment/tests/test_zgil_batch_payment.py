# -*- coding: utf-8 -*-
from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import TransactionCase


class TestZgilBatchPayment(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.bank_journal = cls.env["account.journal"].search(
            [("type", "=", "bank"), ("company_id", "=", cls.company.id)],
            limit=1,
        )
        cls.cash_journal = cls.env["account.journal"].search(
            [("type", "=", "cash"), ("company_id", "=", cls.company.id)],
            limit=1,
        )
        cls.partner = cls.env["res.partner"].create({"name": "Batch Test Vendor"})

    def _create_confirmed_payment(self, journal, payment_type="outbound", amount=100.0):
        payment = self.env["account.payment"].create({
            "partner_id": self.partner.id,
            "partner_type": "supplier" if payment_type == "outbound" else "customer",
            "payment_type": payment_type,
            "journal_id": journal.id,
            "amount": amount,
        })
        payment.action_post()
        return payment

    def test_batch_lifecycle_via_server_action_and_flags(self):
        if not self.bank_journal:
            self.skipTest("No bank journal available in test company")
        p1 = self._create_confirmed_payment(self.bank_journal, "outbound", 150.0)
        p2 = self._create_confirmed_payment(self.bank_journal, "outbound", 250.0)
        self.assertIn(p1.state, ("in_process", "paid"))

        action = (p1 | p2).action_create_zgil_batch_payment()
        batch = self.env["zgil.batch.payment"].browse(action["res_id"])
        self.assertTrue(batch.name.startswith("BATCH/OUT/"))
        self.assertEqual(batch.payment_count, 2)
        self.assertEqual(batch.amount_total, 400.0)
        self.assertEqual(batch.state, "draft")

        batch.action_validate()
        self.assertTrue(all(p.is_sent for p in batch.payment_ids))
        self.assertEqual(batch.state, "sent")

        batch.action_reset_draft()
        self.assertFalse(any(p.is_sent for p in batch.payment_ids))
        self.assertEqual(batch.state, "draft")

    def test_empty_batch_validation_fails(self):
        if not self.bank_journal:
            self.skipTest("No bank journal available in test company")
        batch = self.env["zgil.batch.payment"].create({
            "batch_type": "outbound",
            "journal_id": self.bank_journal.id,
        })
        with self.assertRaises(UserError):
            batch.action_validate()

    def test_mismatched_type_fails(self):
        if not self.bank_journal:
            self.skipTest("No bank journal available in test company")
        p_wrong_type = self._create_confirmed_payment(self.bank_journal, "inbound", 50.0)
        with self.assertRaises(ValidationError):
            self.env["zgil.batch.payment"].create({
                "batch_type": "outbound",
                "journal_id": self.bank_journal.id,
                "payment_ids": [(6, 0, [p_wrong_type.id])],
            })
