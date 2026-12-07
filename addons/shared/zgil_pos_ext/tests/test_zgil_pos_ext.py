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
            "group_ids": [Command.set([
                cls.env.ref("base.group_user").id,
                cls.env.ref("point_of_sale.group_pos_user").id,
            ])],
        })
        if "allowed_warehouse_ids" in cls.env["res.users"]._fields and cls.pos_config.picking_type_id.warehouse_id:
            cls.cashier_user.allowed_warehouse_ids = [Command.set([cls.pos_config.picking_type_id.warehouse_id.id])]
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

    def test_06_pos34_supervisor_variance_approval(self):
        """POS-34: Variance above supervisor limit is blocked until POS Manager approves."""
        from odoo.exceptions import AccessError

        self.pos_config.zgil_supervisor_variance_limit = 10.0
        session = self.env["pos.session"].create({"config_id": self.pos_config.id})
        session.action_pos_session_open()
        self.env["pos.order"].sync_from_ui([
            self._build_order_payload(session, 100.0, [(self.pm_cash, 100.0)], qty=1.0),
        ])
        session.cash_register_balance_end_real = 75.0  # diff 25.0 > limit 10.0
        session.set_zgil_variance_reason("Cash shortage")

        with self.assertRaises(ValidationError):
            session.action_pos_session_closing_control()

        with self.assertRaises(AccessError):
            session.with_user(self.cashier_user).action_approve_cash_variance()

        session.action_approve_cash_variance()
        self.assertTrue(session.zgil_variance_approved_by)
        session.action_pos_session_closing_control()
        self.assertEqual(session.state, "closed")

    def test_07_pos40_online_negative_stock_block(self):
        """POS-40: Online negative stock check blocks selling storable product below qty_available."""
        storable = self.env["product.product"].create({
            "name": "POS40 Storable Item",
            "type": "consu",
            "is_storable": True,
            "list_price": 50.0,
            "available_in_pos": True,
        })
        self.pos_config.zgil_block_negative_stock = True
        res = self.pos_config.zgil_check_online_stock_and_lots([
            {"product_id": storable.id, "qty": 5.0},
        ])
        self.assertFalse(res["ok"])
        self.assertIn("POS-40", res["reason"])

        session = self.env["pos.session"].create({"config_id": self.pos_config.id})
        session.action_pos_session_open()
        payload = self._build_order_payload(session, 50.0, [(self.pm_cash, 50.0)], qty=1.0)
        payload["lines"][0][2]["product_id"] = storable.id
        with self.assertRaises(ValidationError):
            self.env["pos.order"].sync_from_ui([payload])

    def test_08_pos42_expired_lot_blocked(self):
        """POS-42: Selling an expired lot is blocked when zgil_block_expired_lots is enabled."""
        from datetime import timedelta

        lot_prod = self.env["product.product"].create({
            "name": "POS42 Lot Item",
            "type": "consu",
            "is_storable": True,
            "tracking": "lot",
            "use_expiration_date": True,
            "list_price": 50.0,
            "available_in_pos": True,
        })
        expired_lot = self.env["stock.lot"].create({
            "name": "LOT-EXP-001",
            "product_id": lot_prod.id,
            "company_id": self.company.id,
            "expiration_date": fields.Datetime.now() - timedelta(days=5),
        })
        self.env["stock.quant"]._update_available_quantity(
            lot_prod, self.pos_config.picking_type_id.warehouse_id.lot_stock_id, 5.0, lot_id=expired_lot
        )
        self.pos_config.zgil_block_expired_lots = True
        res = self.pos_config.zgil_check_online_stock_and_lots([
            {"product_id": lot_prod.id, "qty": 1.0, "lot_id": expired_lot.id},
        ])
        self.assertFalse(res["ok"])
        self.assertIn("POS-42", res["reason"])

    def test_09_pos69_sync_failure_log(self):
        """POS-69: Offline sync failure monitor tracks pending/failed/synced events."""
        session = self.env["pos.session"].create({"config_id": self.pos_config.id})
        session.action_pos_session_open()
        log = self.env["zgil.pos.sync.log"].log_sync_event({
            "name": "POS-OFFLINE-001",
            "session_id": session.id,
            "cashier_id": self.cashier_emp.id,
            "state": "pending",
        })
        self.assertEqual(log.state, "pending")
        log.action_mark_failed("Network timeout")
        self.assertEqual(log.state, "failed")
        self.assertEqual(log.retry_count, 1)
        log.action_mark_synced()
        self.assertEqual(log.state, "synced")

    def test_10_pos61_daily_sales_summary(self):
        """POS-61, POS-73..80: Daily sales summary SQL view aggregates sales, discounts, and refunds."""
        session = self.env["pos.session"].create({"config_id": self.pos_config.id})
        session.action_pos_session_open()
        self.env["pos.order"].sync_from_ui([
            self._build_order_payload(session, 100.0, [(self.pm_cash, 100.0)], qty=1.0),
            self._build_order_payload(session, -40.0, [(self.pm_cash, -40.0)], qty=-1.0),
        ])
        rows = self.env["zgil.pos.daily.summary"].search([
            ("config_id", "=", self.pos_config.id),
        ])
        self.assertTrue(rows)
        self.assertAlmostEqual(sum(rows.mapped("net_sales")), 60.0, places=2)
        self.assertAlmostEqual(sum(rows.mapped("refund_total")), 40.0, places=2)

    def test_11_pos18_server_discount_cap_and_audit(self):
        """S8-B1 / POS-18 / POS-71: Cashier discount > cap is blocked server-side unless Manager PIN approved."""
        self.pos_config.zgil_max_cashier_discount_pct = 10.0
        mgr_emp = self.env["hr.employee"].create({
            "name": "POS Manager PIN",
            "company_id": self.company.id,
            "pin": "9876",
            "user_id": self.env.user.id,
        })
        self.pos_config.advanced_employee_ids = [Command.link(mgr_emp.id)]

        session = self.env["pos.session"].create({"config_id": self.pos_config.id})
        session.action_pos_session_open()

        payload = self._build_order_payload(session, 50.0, [(self.pm_cash, 50.0)], qty=1.0)
        payload["lines"][0][2]["discount"] = 50.0
        with self.assertRaises(ValidationError):
            self.env["pos.order"].with_user(self.cashier_user).sync_from_ui([payload])

        # With valid Manager PIN in payload -> allowed and audited
        payload_ok = self._build_order_payload(session, 50.0, [(self.pm_cash, 50.0)], qty=1.0)
        payload_ok["lines"][0][2]["discount"] = 50.0
        payload_ok["zgil_discount_approver_pin"] = "9876"
        self.env["pos.order"].with_user(self.cashier_user).sync_from_ui([payload_ok])
        audit = self.env["zgil.pos.audit.log"].search([
            ("session_id", "=", session.id),
            ("action_type", "=", "discount_override"),
            ("approver_id", "=", mgr_emp.id),
        ])
        self.assertTrue(audit)

    def test_12_pos40_pos42_payload_flag_stripped_and_expired_lot_e2e(self):
        """S8-B2 & S8-m2: Payload zgil_is_offline_sync is stripped; expired lot with stock is blocked via sync_from_ui."""
        from datetime import timedelta

        storable = self.env["product.product"].create({
            "name": "POS40 Zero Stock",
            "type": "consu",
            "is_storable": True,
            "list_price": 50.0,
            "available_in_pos": True,
        })
        lot_prod = self.env["product.product"].create({
            "name": "POS42 In-Stock Lot Item",
            "type": "consu",
            "is_storable": True,
            "tracking": "lot",
            "use_expiration_date": True,
            "list_price": 50.0,
            "available_in_pos": True,
        })
        expired_lot = self.env["stock.lot"].create({
            "name": "LOT-EXP-E2E",
            "product_id": lot_prod.id,
            "company_id": self.company.id,
            "expiration_date": fields.Datetime.now() - timedelta(days=3),
        })
        wh = self.pos_config.picking_type_id.warehouse_id
        self.env["stock.quant"]._update_available_quantity(lot_prod, wh.lot_stock_id, 5.0, lot_id=expired_lot)

        self.pos_config.write({
            "zgil_block_negative_stock": True,
            "zgil_block_expired_lots": True,
        })
        session = self.env["pos.session"].create({"config_id": self.pos_config.id})
        session.action_pos_session_open()

        # S8-B2: Payload flag zgil_is_offline_sync=True must NOT bypass POS-40
        p_stock = self._build_order_payload(session, 50.0, [(self.pm_cash, 50.0)], qty=1.0)
        p_stock["lines"][0][2]["product_id"] = storable.id
        p_stock["zgil_is_offline_sync"] = True
        with self.assertRaises(ValidationError):
            self.env["pos.order"].with_user(self.cashier_user).sync_from_ui([p_stock])

        # S8-m2: In-stock product with expired lot must be blocked end-to-end by POS-42
        p_lot = self._build_order_payload(session, 50.0, [(self.pm_cash, 50.0)], qty=1.0)
        p_lot["lines"][0][2]["product_id"] = lot_prod.id
        p_lot["lines"][0][2]["pack_lot_ids"] = [[0, 0, {"lot_name": "LOT-EXP-E2E"}]]
        p_lot["zgil_is_offline_sync"] = True
        with self.assertRaises(ValidationError) as ctx:
            self.env["pos.order"].with_user(self.cashier_user).sync_from_ui([p_lot])
        self.assertIn("POS-42", str(ctx.exception))

    def test_13_pos71_server_price_override_blocked_and_audited(self):
        """S8r2-B1 / POS-71: Price override below list_price is blocked server-side unless Manager PIN approved."""
        mgr_emp = self.env["hr.employee"].create({
            "name": "POS Price Mgr",
            "company_id": self.company.id,
            "pin": "4321",
            "user_id": self.env.user.id,
        })
        self.pos_config.advanced_employee_ids = [Command.link(mgr_emp.id)]
        session = self.env["pos.session"].create({"config_id": self.pos_config.id})
        session.action_pos_session_open()

        # self.product has list_price=100.0; cashier tries to sell at 1.00
        bad_payload = self._build_order_payload(session, 1.0, [(self.pm_cash, 1.0)], qty=1.0)
        bad_payload["lines"][0][2]["price_unit"] = 1.0
        with self.assertRaises(ValidationError) as ctx:
            self.env["pos.order"].with_user(self.cashier_user).sync_from_ui([bad_payload])
        self.assertIn("POS-71", str(ctx.exception))

        # With valid Manager PIN -> succeeds and logs price_override
        ok_payload = self._build_order_payload(session, 50.0, [(self.pm_cash, 50.0)], qty=1.0)
        ok_payload["lines"][0][2]["price_unit"] = 50.0
        ok_payload["zgil_price_approver_pin"] = "4321"
        self.env["pos.order"].with_user(self.cashier_user).sync_from_ui([ok_payload])
        audit = self.env["zgil.pos.audit.log"].search([
            ("session_id", "=", session.id),
            ("action_type", "=", "price_override"),
            ("approver_id", "=", mgr_emp.id),
        ])
        self.assertTrue(audit)

    def test_14_pos40_multi_lot_qty_not_double_counted(self):
        """S8r2-M1 / POS-40: A single line of qty 2 across two lots against 2 units on hand succeeds."""
        lot_prod = self.env["product.product"].create({
            "name": "POS40 Multi-Lot Item",
            "type": "consu",
            "is_storable": True,
            "tracking": "lot",
            "list_price": 100.0,
            "available_in_pos": True,
        })
        lot_a = self.env["stock.lot"].create({"name": "LOT-A", "product_id": lot_prod.id, "company_id": self.company.id})
        lot_b = self.env["stock.lot"].create({"name": "LOT-B", "product_id": lot_prod.id, "company_id": self.company.id})
        wh = self.pos_config.picking_type_id.warehouse_id
        self.env["stock.quant"]._update_available_quantity(lot_prod, wh.lot_stock_id, 1.0, lot_id=lot_a)
        self.env["stock.quant"]._update_available_quantity(lot_prod, wh.lot_stock_id, 1.0, lot_id=lot_b)

        self.pos_config.zgil_block_negative_stock = True
        session = self.env["pos.session"].create({"config_id": self.pos_config.id})
        session.action_pos_session_open()

        payload = self._build_order_payload(session, 200.0, [(self.pm_cash, 200.0)], qty=2.0)
        payload["lines"][0][2]["product_id"] = lot_prod.id
        payload["lines"][0][2]["pack_lot_ids"] = [
            [0, 0, {"lot_name": "LOT-A"}],
            [0, 0, {"lot_name": "LOT-B"}],
        ]
        # Verify stock check directly and via sync_from_ui (POS-40 must not double-count qty)
        check = self.pos_config.zgil_check_online_stock_and_lots([{
            "product_id": lot_prod.id,
            "qty": 2.0,
            "lot_names": ["LOT-A", "LOT-B"],
        }])
        self.assertTrue(check["ok"])
        self.cashier_user.group_ids = [Command.link(self.env.ref("stock.group_stock_user").id)]
        res = self.env["pos.order"].with_user(self.cashier_user).sync_from_ui([payload])
        self.assertTrue(res.get("pos.order"))

    def test_15_pos18_ui_audit_uuid_flow_and_default_cap(self):
        """S8r2-M2 & S8r2-m1: Fresh config defaults to 10% cap; UI audit row keyed by uuid unlocks sync."""
        fresh_cfg = self.env["pos.config"].create({
            "name": "Fresh Default Cap Till",
            "company_id": self.company.id,
            "journal_id": self.sales_journal.id,
            "payment_method_ids": [Command.set([self.pm_card.id])],
        })
        self.assertAlmostEqual(fresh_cfg.zgil_max_cashier_discount_pct, 10.0, places=2)

        mgr_emp = self.env["hr.employee"].create({
            "name": "POS UI Flow Mgr",
            "company_id": self.company.id,
            "pin": "5555",
            "user_id": self.env.user.id,
        })
        fresh_cfg.advanced_employee_ids = [Command.link(mgr_emp.id)]
        session = self.env["pos.session"].create({"config_id": fresh_cfg.id})
        session.action_pos_session_open()

        order_uuid = str(uuid.uuid4())
        # Step 1 (UI): cashier logs audit row with client-generated pos_reference + order_uuid
        self.env["zgil.pos.audit.log"].with_user(self.cashier_user).log_pos_exception({
            "session_id": session.id,
            "order_uuid": order_uuid,
            "pos_reference": "Order 00042-001-0007",
            "cashier_id": self.cashier_emp.id,
            "approver_pin": "5555",
            "action_type": "discount_override",
            "details": "UI flow 50% discount",
        })
        # Step 2 (UI): sync_from_ui sends the order with that uuid (without PIN in order payload)
        payload = self._build_order_payload(session, 50.0, [(self.pm_card, 50.0)], qty=1.0, order_uuid=order_uuid)
        payload["lines"][0][2]["discount"] = 50.0
        res = self.env["pos.order"].with_user(self.cashier_user).sync_from_ui([payload])
        order = self.env["pos.order"].browse(res["pos.order"][0]["id"])
        self.assertEqual(order.state, "paid")
        # F-M1: Exactly one audit row linked to the synced order (not duplicated)
        audit_rows = self.env["zgil.pos.audit.log"].search([
            ("order_id", "=", order.id),
            ("action_type", "=", "discount_override"),
        ])
        self.assertEqual(len(audit_rows), 1)

    def test_16_f_b3_default_stock_and_expiry_active(self):
        """F-B3: Fresh pos.config has zgil_block_negative_stock=True and zgil_block_expired_lots=True by default."""
        from datetime import timedelta

        fresh_cfg = self.env["pos.config"].create({
            "name": "Fresh Default Safety Till",
            "company_id": self.company.id,
            "journal_id": self.sales_journal.id,
            "payment_method_ids": [Command.set([self.pm_card.id])],
        })
        self.assertTrue(fresh_cfg.zgil_block_negative_stock)
        self.assertTrue(fresh_cfg.zgil_block_expired_lots)

        storable = self.env["product.product"].create({
            "name": "Default Block Storable",
            "type": "consu",
            "is_storable": True,
            "list_price": 50.0,
            "available_in_pos": True,
        })
        res_stock = fresh_cfg.zgil_check_online_stock_and_lots([{"product_id": storable.id, "qty": 1.0}])
        self.assertFalse(res_stock["ok"])

        lot_prod = self.env["product.product"].create({
            "name": "Default Block Lot",
            "type": "consu",
            "is_storable": True,
            "tracking": "lot",
            "use_expiration_date": True,
            "list_price": 50.0,
            "available_in_pos": True,
        })
        exp_lot = self.env["stock.lot"].create({
            "name": "LOT-DEF-EXP",
            "product_id": lot_prod.id,
            "company_id": self.company.id,
            "expiration_date": fields.Datetime.now() - timedelta(days=2),
        })
        wh = fresh_cfg.picking_type_id.warehouse_id
        self.env["stock.quant"]._update_available_quantity(lot_prod, wh.lot_stock_id, 5.0, lot_id=exp_lot)
        res_lot = fresh_cfg.zgil_check_online_stock_and_lots([{"product_id": lot_prod.id, "qty": 1.0, "lot_name": "LOT-DEF-EXP"}])
        self.assertFalse(res_lot["ok"])

    def test_17_f_m3_refund_price_manipulation_and_audit(self):
        """F-m3 & F-M3: Refund price manipulation is blocked without manager PIN; valid refunds log audit row."""
        session = self.env["pos.session"].create({"config_id": self.pos_config.id})
        session.action_pos_session_open()

        # Cashier attempts refund with inflated unit price (250 vs list_price 100)
        bad_refund = self._build_order_payload(session, -250.0, [(self.pm_card, -250.0)], qty=-1.0)
        bad_refund["lines"][0][2]["price_unit"] = 250.0
        with self.assertRaises(ValidationError) as ctx:
            self.env["pos.order"].with_user(self.cashier_user).sync_from_ui([bad_refund])
        self.assertIn("POS-71", str(ctx.exception))

        # Legitimate refund at list_price=100 succeeds and creates a refund audit row
        ok_refund = self._build_order_payload(session, -100.0, [(self.pm_card, -100.0)], qty=-1.0)
        res = self.env["pos.order"].with_user(self.cashier_user).sync_from_ui([ok_refund])
        order = self.env["pos.order"].browse(res["pos.order"][0]["id"])
        self.assertEqual(order.state, "paid")
        refund_log = self.env["zgil.pos.audit.log"].search([
            ("order_id", "=", order.id),
            ("action_type", "=", "refund"),
        ])
        self.assertTrue(refund_log)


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
