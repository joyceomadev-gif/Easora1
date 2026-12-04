# -*- coding: utf-8 -*-
import uuid

from odoo import Command, fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "zgil_sales_ext")
class TestZgilSalesExt(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.income_acc = cls.env["account.account"].search(
            [("company_ids", "in", cls.company.id), ("account_type", "=", "income")], limit=1
        ) or cls.env["account.account"].create({
            "name": "Sales Income",
            "code": "400200",
            "account_type": "income",
            "company_ids": [Command.link(cls.company.id)],
        })
        cls.sales_j = cls.env["account.journal"].search(
            [("company_id", "=", cls.company.id), ("type", "=", "sale")], limit=1
        ) or cls.env["account.journal"].create({
            "name": "POS Sales", "code": "SLPOS", "type": "sale",
            "default_account_id": cls.income_acc.id, "company_id": cls.company.id,
        })
        cls.pm_pay_later = cls.env["pos.payment.method"].create({
            "name": "Customer Account",
            "company_id": cls.company.id,
        })
        cls.pos_config = cls.env["pos.config"].create({
            "name": "Credit Test Till",
            "company_id": cls.company.id,
            "journal_id": cls.sales_j.id,
            "payment_method_ids": [Command.set([cls.pm_pay_later.id])],
        })
        cls.product = cls.env["product.product"].create({
            "name": "Credit Test Item",
            "type": "consu",
            "list_price": 100.0,
            "available_in_pos": True,
        })
        cls.sales_user = cls.env["res.users"].create({
            "name": "Salesperson",
            "login": "zgil_salesperson",
            "email": "sales@zgil.test",
            "group_ids": [Command.set([cls.env.ref("sales_team.group_sale_salesman").id])],
        })
        cls.sales_manager = cls.env["res.users"].create({
            "name": "Sales Manager",
            "login": "zgil_sales_mgr",
            "email": "sales_mgr@zgil.test",
            "group_ids": [Command.set([cls.env.ref("sales_team.group_sale_manager").id])],
        })

    def test_01_credit_limit_zero_skipped(self):
        """AR-04: credit_limit == 0 skips credit checks on SO and POS Customer Account."""
        partner = self.env["res.partner"].create({"name": "Zero Limit Customer", "credit_limit": 0.0})
        so = self.env["sale.order"].create({
            "partner_id": partner.id,
            "order_line": [Command.create({"product_id": self.product.id, "product_uom_qty": 10.0, "price_unit": 100.0})],
        })
        so.action_confirm()
        self.assertEqual(so.state, "sale")

    def test_02_so_credit_limit_blocked_and_override(self):
        """AR-04: Exceeding credit_limit blocks SO confirm until Manager overrides."""
        partner = self.env["res.partner"].create({"name": "Capped Customer", "credit_limit": 500.0})
        so = self.env["sale.order"].create({
            "partner_id": partner.id,
            "order_line": [Command.create({"product_id": self.product.id, "product_uom_qty": 6.0, "price_unit": 100.0})],
        })
        with self.assertRaises(ValidationError):
            so.action_confirm()

        with self.assertRaises(AccessError):
            so.with_user(self.sales_user).action_zgil_credit_override()

        so.with_user(self.sales_manager).action_zgil_credit_override()
        self.assertTrue(so.zgil_credit_override)
        so.action_confirm()
        self.assertEqual(so.state, "sale")

    def test_03_pos_customer_account_credit_limit(self):
        """POS-47: POS Customer Account (pay_later) enforces credit_limit."""
        partner = self.env["res.partner"].create({"name": "POS Credit Customer", "credit_limit": 500.0})
        session = self.env["pos.session"].create({"config_id": self.pos_config.id})
        session.action_pos_session_open()

        def _pos_payload(amt):
            uid_str = str(uuid.uuid4())
            return {
                "uuid": uid_str,
                "name": f"POS {uid_str[:8]}",
                "session_id": session.id,
                "user_id": self.env.user.id,
                "partner_id": partner.id,
                "date_order": fields.Datetime.to_string(fields.Datetime.now()),
                "amount_total": amt,
                "amount_paid": amt,
                "amount_tax": 0.0,
                "amount_return": 0.0,
                "state": "paid",
                "lines": [[0, 0, {
                    "product_id": self.product.id,
                    "qty": amt / 100.0,
                    "price_unit": 100.0,
                    "price_subtotal": amt,
                    "price_subtotal_incl": amt,
                    "discount": 0.0,
                }]],
                "payment_ids": [[0, 0, {
                    "payment_method_id": self.pm_pay_later.id,
                    "amount": amt,
                    "payment_date": fields.Datetime.to_string(fields.Datetime.now()),
                }]],
            }

        # 600 > 500 -> blocked
        with self.assertRaises(ValidationError):
            self.env["pos.order"].sync_from_ui([_pos_payload(600.0)])

        # 400 <= 500 -> allowed
        self.env["pos.order"].sync_from_ui([_pos_payload(400.0)])
        self.assertEqual(len(session.order_ids), 1)

    def test_03_ar05_credit_override_tier_and_crm21_discount(self):
        """AR-05: Credit override request tier approval; CRM-21: zgil_max_discount computation."""
        partner = self.env["res.partner"].create({"name": "AR05 Capped Customer", "credit_limit": 500.0})
        so = self.env["sale.order"].create({
            "partner_id": partner.id,
            "order_line": [Command.create({
                "product_id": self.product.id,
                "product_uom_qty": 10.0,
                "price_unit": 100.0,
                "discount": 15.0,
            })],
        })
        self.assertAlmostEqual(so.zgil_max_discount, 15.0)
        with self.assertRaises(ValidationError):
            so.action_confirm()

        Model = self.env["ir.model"]
        self.env["tier.definition"].create({
            "name": "Credit Override Tier",
            "model_id": Model._get_id("zgil.credit.override.request"),
            "review_type": "group",
            "reviewer_group_id": self.env.ref("sales_team.group_sale_manager").id,
            "company_id": self.env.company.id,
        })
        req = self.env["zgil.credit.override.request"].create({
            "name": "COR-001",
            "sale_order_id": so.id,
            "reason": "VIP customer seasonal peak",
        })
        with self.assertRaises(ValidationError):
            req.action_approve()

        req.request_validation()
        req.with_user(self.sales_manager).validate_tier()
        req.action_approve()
        self.assertEqual(req.state, "approved")
        self.assertTrue(so.zgil_credit_override)
        # CRM-21 discount tier (> 10%) is active by default, so validate it before confirming
        so.request_validation()
        so.with_user(self.sales_manager).validate_tier()
        so.invalidate_recordset(["need_validation"])
        so.action_confirm()
        self.assertEqual(so.state, "sale")

    def test_04_crm21_discount_tier_threshold(self):
        """CRM-21: Shipped discount tier is active by default and gates quotes with zgil_max_discount > 10%."""
        tier_def = self.env.ref("zgil_sales_ext.tier_def_sale_order_discount_crm21")
        self.assertTrue(tier_def.active)
        partner = self.env["res.partner"].create({"name": "CRM21 Customer", "credit_limit": 0.0})

        so_low = self.env["sale.order"].create({
            "partner_id": partner.id,
            "order_line": [Command.create({
                "product_id": self.product.id, "product_uom_qty": 1.0, "price_unit": 100.0, "discount": 5.0,
            })],
        })
        self.assertFalse(so_low.need_validation)

        so_high = self.env["sale.order"].create({
            "partner_id": partner.id,
            "order_line": [Command.create({
                "product_id": self.product.id, "product_uom_qty": 1.0, "price_unit": 100.0, "discount": 15.0,
            })],
        })
        self.assertTrue(so_high.need_validation)
        so_high.request_validation()
        so_high.with_user(self.sales_manager).validate_tier()
        self.assertEqual(so_high.validation_status, "validated")
