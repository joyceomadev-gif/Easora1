# -*- coding: utf-8 -*-
import json
import uuid

from odoo import Command, fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import HttpCase, TransactionCase, tagged


@tagged("post_install", "-at_install", "zgil_pos_ext")
class TestZgilPosExt(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company

        # Ensure Chart of Accounts / core accounts exist
        cls.income_account = cls.env["account.account"].search(
            [("company_ids", "in", cls.company.id), ("account_type", "=", "income")], limit=1
        )
        if not cls.income_account:
            cls.income_account = cls.env["account.account"].create({
                "name": "POS Sales Income",
                "code": "400100",
                "account_type": "income",
                "company_ids": [Command.link(cls.company.id)],
            })
        cls.receivable_account = cls.env["account.account"].search(
            [("company_ids", "in", cls.company.id), ("account_type", "=", "asset_receivable")], limit=1
        )
        if not cls.receivable_account:
            cls.receivable_account = cls.env["account.account"].create({
                "name": "POS Receivable",
                "code": "120100",
                "account_type": "asset_receivable",
                "reconcile": True,
                "company_ids": [Command.link(cls.company.id)],
            })

        cls.sales_journal = cls.env["account.journal"].search(
            [("company_id", "=", cls.company.id), ("type", "=", "sale")], limit=1
        )
        if not cls.sales_journal:
            cls.sales_journal = cls.env["account.journal"].create({
                "name": "POS Sales",
                "code": "POSS",
                "type": "sale",
                "default_account_id": cls.income_account.id,
                "company_id": cls.company.id,
            })

        cls.cash_journal = cls.env["account.journal"].search(
            [("company_id", "=", cls.company.id), ("type", "=", "cash")], limit=1
        )
        if not cls.cash_journal:
            cls.cash_journal = cls.env["account.journal"].create({
                "name": "POS Cash",
                "code": "PCSH",
                "type": "cash",
                "company_id": cls.company.id,
            })

        cls.bank_journal = cls.env["account.journal"].search(
            [("company_id", "=", cls.company.id), ("type", "=", "bank")], limit=1
        )
        if not cls.bank_journal:
            cls.bank_journal = cls.env["account.journal"].create({
                "name": "POS Bank",
                "code": "PBNK",
                "type": "bank",
                "company_id": cls.company.id,
            })

        # Analytic plan + branch analytic account
        cls.analytic_plan = cls.env["account.analytic.plan"].search([], limit=1)
        if not cls.analytic_plan:
            cls.analytic_plan = cls.env["account.analytic.plan"].create({"name": "Branches"})
        cls.branch_analytic = cls.env["account.analytic.account"].create({
            "name": "Lagos Branch",
            "plan_id": cls.analytic_plan.id,
            "company_id": cls.company.id,
        })

        # Payment methods
        cls.pm_cash = cls.env["pos.payment.method"].create({
            "name": "Cash",
            "is_cash_count": True,
            "journal_id": cls.cash_journal.id,
            "company_id": cls.company.id,
        })
        cls.pm_card = cls.env["pos.payment.method"].create({
            "name": "Card",
            "is_cash_count": False,
            "journal_id": cls.bank_journal.id,
            "company_id": cls.company.id,
        })

        cls.pos_config = cls.env["pos.config"].create({
            "name": "Lagos Till 1",
            "company_id": cls.company.id,
            "journal_id": cls.sales_journal.id,
            "cash_control": True,
            "branch_analytic_account_id": cls.branch_analytic.id,
            "zgil_variance_tolerance": 5.0,
            "payment_method_ids": [Command.set([cls.pm_cash.id, cls.pm_card.id])],
        })

        cls.product = cls.env["product.product"].create({
            "name": "POS Control Item",
            "type": "consu",
            "list_price": 100.0,
            "available_in_pos": True,
            "property_account_income_id": cls.income_account.id,
        })

        cls.cashier_user = cls.env["res.users"].create({
            "name": "POS Cashier",
            "login": "zgil_pos_cashier",
            "email": "pos_cashier@zgil.test",
            "group_ids": [Command.set([cls.env.ref("point_of_sale.group_pos_user").id])],
        })
        cls.cashier_emp = cls.env["hr.employee"].create({
            "name": "Cashier One",
            "user_id": cls.cashier_user.id,
            "company_id": cls.company.id,
        })

    def _build_order_payload(self, session, amount, payments, qty=1.0, state="paid", order_uuid=None):
        uid_str = order_uuid or str(uuid.uuid4())
        return {
            "uuid": uid_str,
            "name": f"Order {uid_str[:8]}",
            "session_id": session.id,
            "user_id": self.env.user.id,
            "employee_id": self.cashier_emp.id,
            "date_order": fields.Datetime.to_string(fields.Datetime.now()),
            "amount_total": amount,
            "amount_paid": sum(p[1] for p in payments),
            "amount_tax": 0.0,
            "amount_return": 0.0,
            "state": state,
            "lines": [
                [0, 0, {
                    "product_id": self.product.id,
                    "qty": qty,
                    "price_unit": 100.0,
                    "price_subtotal": amount,
                    "price_subtotal_incl": amount,
                    "discount": 0.0,
                }]
            ],
            "payment_ids": [
                [0, 0, {
                    "payment_method_id": pm.id,
                    "amount": amt,
                    "payment_date": fields.Datetime.to_string(fields.Datetime.now()),
                }]
                for pm, amt in payments
            ],
        }

    def test_01_branch_analytic_propagation_and_sales_refund(self):
        """POS-02: Cash, card, split sales and refund propagate branch analytic distribution."""
        session = self.env["pos.session"].create({"config_id": self.pos_config.id})
        session.action_pos_session_open()

        # Cash, Card, Split, and Refund orders
        self.env["pos.order"].sync_from_ui([
            self._build_order_payload(session, 100.0, [(self.pm_cash, 100.0)], qty=1.0),
            self._build_order_payload(session, 200.0, [(self.pm_card, 200.0)], qty=2.0),
            self._build_order_payload(session, 150.0, [(self.pm_cash, 50.0), (self.pm_card, 100.0)], qty=1.5),
            self._build_order_payload(session, -100.0, [(self.pm_cash, -100.0)], qty=-1.0),
        ])

        expected_dist = {str(self.branch_analytic.id): 100}
        for line in session.order_ids.lines:
            self.assertEqual(line.analytic_distribution, expected_dist)

        # Close session with matching cash (100 + 50 - 100 = 50.0)
        session.cash_register_balance_end_real = 50.0
        session.action_pos_session_closing_control()
        self.assertEqual(session.state, "closed")

        sale_move_lines = session.move_id.line_ids.filtered(lambda l: l.account_id == self.income_account)
        self.assertTrue(sale_move_lines)
        for ml in sale_move_lines:
            self.assertEqual(ml.analytic_distribution, expected_dist)

    def test_02_cash_variance_tolerance_and_reason(self):
        """POS-33: Variance <= tolerance closes; > tolerance requires zgil_variance_reason."""
        session = self.env["pos.session"].create({"config_id": self.pos_config.id})
        session.action_pos_session_open()
        self.env["pos.order"].sync_from_ui([
            self._build_order_payload(session, 100.0, [(self.pm_cash, 100.0)], qty=1.0),
        ])

        # Difference = 20.0 > tolerance 5.0 without reason -> blocked
        session.cash_register_balance_end_real = 80.0
        with self.assertRaises(ValidationError):
            session.close_session_from_ui()
        with self.assertRaises(ValidationError):
            session.action_pos_session_closing_control()

        # Provide reason -> closes cleanly
        session.set_zgil_variance_reason("Shortage verified by supervisor")
        session.action_pos_session_closing_control()
        self.assertEqual(session.state, "closed")

        # Second session: difference 3.0 <= tolerance 5.0 without reason -> closes cleanly
        session2 = self.env["pos.session"].create({"config_id": self.pos_config.id})
        session2.action_pos_session_open()
        self.env["pos.order"].sync_from_ui([
            self._build_order_payload(session2, 100.0, [(self.pm_cash, 100.0)], qty=1.0),
        ])
        session2.cash_register_balance_end_real = session2.cash_register_balance_start + 97.0
        session2.action_pos_session_closing_control()
        self.assertEqual(session2.state, "closed")

    def test_03_draft_order_close_block_and_shift_retrieval(self):
        """POS-23: Open draft orders block session close and remain retrievable across shifts."""
        session = self.env["pos.session"].create({"config_id": self.pos_config.id})
        session.action_pos_session_open()
        self.env["pos.order"].sync_from_ui([
            self._build_order_payload(session, 100.0, [], qty=1.0, state="draft"),
        ])
        draft_orders = session.order_ids.filtered(lambda o: o.state == "draft")
        self.assertEqual(len(draft_orders), 1)
        self.assertEqual(draft_orders.employee_id, self.cashier_emp)

        with self.assertRaises(UserError):
            session.action_pos_session_closing_control()

    def test_04_order_delete_lockdown_and_audit_log(self):
        """PRL-05, PRL-13, POS-72: Cashier cannot delete orders; paid orders immutable; audit log records exceptions."""
        session = self.env["pos.session"].create({"config_id": self.pos_config.id})
        session.action_pos_session_open()
        self.env["pos.order"].sync_from_ui([
            self._build_order_payload(session, 100.0, [(self.pm_cash, 100.0)], qty=1.0, state="paid"),
        ])
        order = session.order_ids[0]

        with self.assertRaises(UserError):
            order.with_user(self.cashier_user).unlink()
        with self.assertRaises(UserError):
            order.unlink()

        log_id = self.env["zgil.pos.audit.log"].log_pos_exception({
            "session_id": session.id,
            "order_id": order.id,
            "pos_reference": order.pos_reference,
            "cashier_id": self.cashier_emp.id,
            "approver_id": self.cashier_emp.id,
            "action_type": "reprint",
            "details": "Authorized manager PIN reprint",
        })
        log = self.env["zgil.pos.audit.log"].browse(log_id)
        self.assertEqual(log.action_type, "reprint")

        list_view = self.env.ref("zgil_pos_ext.view_zgil_pos_audit_log_list")
        self.assertIn('create="0"', list_view.arch_db)
        self.assertIn('edit="0"', list_view.arch_db)
        self.assertIn('delete="0"', list_view.arch_db)

    def test_05_offline_sync_idempotency_single_gl_posting(self):
        """PRL-12: Repeated/retried offline order sync with same UUID creates 1 order and 1 GL posting."""
        session = self.env["pos.session"].create({"config_id": self.pos_config.id})
        session.action_pos_session_open()

        fixed_uuid = str(uuid.uuid4())
        payload = self._build_order_payload(session, 100.0, [(self.pm_cash, 100.0)], qty=1.0, order_uuid=fixed_uuid)
        self.env["pos.order"].sync_from_ui([payload])
        self.env["pos.order"].sync_from_ui([payload])  # retry

        matched_orders = self.env["pos.order"].search([("uuid", "=", fixed_uuid)])
        self.assertEqual(len(matched_orders), 1)

        session.cash_register_balance_end_real = 100.0
        session.action_pos_session_closing_control()
        income_lines = session.move_id.line_ids.filtered(lambda l: l.account_id == self.income_account)
        self.assertEqual(sum(income_lines.mapped("credit")), 100.0)


@tagged("post_install", "-at_install", "zgil_pos_ext")
class TestZgilPosHttp(HttpCase):
    def test_06_http_pos_ui_and_audit_rpc(self):
        """HTTP tour smoke test: POS UI loads with zgil_pos_ext assets and audit RPC works over HTTP."""
        company = self.env.company
        income_acc = self.env["account.account"].search(
            [("company_ids", "in", company.id), ("account_type", "=", "income")], limit=1
        ) or self.env["account.account"].create({
            "name": "HTTP POS Sales",
            "code": "400199",
            "account_type": "income",
            "company_ids": [Command.link(company.id)],
        })
        sales_j = self.env["account.journal"].search(
            [("company_id", "=", company.id), ("type", "=", "sale")], limit=1
        ) or self.env["account.journal"].create({
            "name": "HTTP POS Sales",
            "code": "HPOS",
            "type": "sale",
            "default_account_id": income_acc.id,
            "company_id": company.id,
        })
        cash_j = self.env["account.journal"].search(
            [("company_id", "=", company.id), ("type", "=", "cash")], limit=1
        ) or self.env["account.journal"].create({
            "name": "HTTP POS Cash",
            "code": "HPCS",
            "type": "cash",
            "company_id": company.id,
        })
        pm = self.env["pos.payment.method"].create({
            "name": "HTTP Cash",
            "is_cash_count": True,
            "journal_id": cash_j.id,
            "company_id": company.id,
        })
        cfg = self.env["pos.config"].create({
            "name": "HTTP Till",
            "company_id": company.id,
            "journal_id": sales_j.id,
            "payment_method_ids": [Command.set([pm.id])],
        })
        session = self.env["pos.session"].create({"config_id": cfg.id})
        session.action_pos_session_open()

        if "saas.client.config" in self.env:
            cfg_saas = self.env["saas.client.config"].sudo().search([], limit=1)
            if cfg_saas:
                cfg_saas.write({"status": "running"})
            else:
                self.env["saas.client.config"].sudo().create({
                    "tenant_id": "test_tenant",
                    "status": "running",
                })
        self.authenticate("admin", "admin")
        resp = self.url_open(f"/pos/ui?config_id={cfg.id}")
        self.assertEqual(resp.status_code, 200)

        rpc_resp = self.url_open(
            "/web/dataset/call_kw/zgil.pos.audit.log/log_pos_exception",
            data=json.dumps({
                "jsonrpc": "2.0",
                "method": "call",
                "params": {
                    "model": "zgil.pos.audit.log",
                    "method": "log_pos_exception",
                    "args": [{
                        "session_id": session.id,
                        "pos_reference": "HTTP-001",
                        "action_type": "discount_override",
                        "details": "HTTP RPC test",
                    }],
                    "kwargs": {},
                },
            }),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(rpc_resp.status_code, 200)
        payload = rpc_resp.json()
        self.assertTrue(payload.get("result"))
