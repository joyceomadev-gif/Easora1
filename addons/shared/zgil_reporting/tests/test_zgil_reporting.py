# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import Command, fields
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "zgil_reporting")
class TestZgilReporting(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env["stock.warehouse"].search([("company_id", "=", cls.company.id)], limit=1)
        cls.product = cls.env["product.product"].create({
            "name": "Ageing Test Product",
            "type": "consu",
            "is_storable": True,
            "standard_price": 50.0,
        })

    def test_01_inv35_stock_ageing_buckets(self):
        """INV-35: Stock ageing SQL view classifies quants into 0-30, 31-60, 61-90, and 90+ buckets."""
        Quant = self.env["stock.quant"]
        now = fields.Datetime.now()
        q_fresh = Quant.create({
            "product_id": self.product.id,
            "location_id": self.warehouse.lot_stock_id.id,
            "quantity": 10.0,
            "in_date": now - timedelta(days=5),
        })
        loc2 = self.env["stock.location"].create({
            "name": "Ageing Bin 2",
            "usage": "internal",
            "location_id": self.warehouse.view_location_id.id,
        })
        q_mid = Quant.create({
            "product_id": self.product.id,
            "location_id": loc2.id,
            "quantity": 4.0,
            "in_date": now - timedelta(days=45),
        })
        loc3 = self.env["stock.location"].create({
            "name": "Ageing Bin 3",
            "usage": "internal",
            "location_id": self.warehouse.view_location_id.id,
        })
        q_old = Quant.create({
            "product_id": self.product.id,
            "location_id": loc3.id,
            "quantity": 2.0,
            "in_date": now - timedelta(days=100),
        })

        Report = self.env["zgil.stock.ageing.report"]
        r_fresh = Report.browse(q_fresh.id)
        r_mid = Report.browse(q_mid.id)
        r_old = Report.browse(q_old.id)

        self.assertEqual(r_fresh.age_bucket, "0_30")
        self.assertEqual(r_fresh.qty_0_30, 10.0)
        self.assertEqual(r_mid.age_bucket, "31_60")
        self.assertEqual(r_mid.qty_31_60, 4.0)
        self.assertEqual(r_old.age_bucket, "90_plus")
        self.assertEqual(r_old.qty_90_plus, 2.0)

    def test_02_csh12_cash_position_and_rpt20_kpi(self):
        """CSH-12 & RPT-20: Cash position view reflects posted cash/bank journal balances and KPI snapshot."""
        cash_journal = self.env["account.journal"].search(
            [("company_id", "=", self.company.id), ("type", "=", "cash"), ("default_account_id", "!=", False)],
            limit=1,
        )
        if not cash_journal:
            cash_acc = self.env["account.account"].create({
                "name": "Test Cash GL",
                "code": "101999",
                "account_type": "asset_cash",
                "company_ids": [Command.link(self.company.id)],
            })
            cash_journal = self.env["account.journal"].create({
                "name": "Test Cash Journal",
                "code": "TCSH",
                "type": "cash",
                "default_account_id": cash_acc.id,
                "company_id": self.company.id,
            })
        offset_acc = self.env["account.account"].search(
            [("company_ids", "in", self.company.id), ("account_type", "=", "income")],
            limit=1,
        ) or self.env["account.account"].create({
            "name": "Test Offset Income",
            "code": "400999",
            "account_type": "income",
            "company_ids": [Command.link(self.company.id)],
        })

        before = self.env["zgil.cash.position.report"].search([
            ("journal_id", "=", cash_journal.id),
        ]).balance

        move = self.env["account.move"].create({
            "move_type": "entry",
            "journal_id": cash_journal.id,
            "date": fields.Date.today(),
            "line_ids": [
                Command.create({"account_id": cash_journal.default_account_id.id, "debit": 2500.0, "credit": 0.0}),
                Command.create({"account_id": offset_acc.id, "debit": 0.0, "credit": 2500.0}),
            ],
        })
        move.action_post()

        self.env.flush_all()
        self.env["zgil.cash.position.report"].invalidate_model()
        after = self.env["zgil.cash.position.report"].search([
            ("journal_id", "=", cash_journal.id),
        ]).balance
        self.assertAlmostEqual(after - before, 2500.0, places=2)

        kpi = self.env["zgil.management.kpi"].search([("company_id", "=", self.company.id)], limit=1)
        self.assertTrue(kpi)
        self.assertGreaterEqual(kpi.cash_balance, 2500.0)

        self.env.flush_all()
        self.env["zgil.financial.ratios"].invalidate_model()
        ratios = self.env["zgil.financial.ratios"].search([("company_id", "=", self.company.id)], limit=1)
        self.assertTrue(ratios)
        self.assertGreaterEqual(ratios.revenue, 2500.0)

    def test_03_abc_analysis_classification(self):
        """F5: ABC analysis ranks products descending by value and assigns A/B/C classes."""
        p_a = self.env["product.product"].create({
            "name": "ABC Class A Item", "type": "consu", "is_storable": True, "standard_price": 800.0,
        })
        p_b = self.env["product.product"].create({
            "name": "ABC Class B Item", "type": "consu", "is_storable": True, "standard_price": 150.0,
        })
        p_c = self.env["product.product"].create({
            "name": "ABC Class C Item", "type": "consu", "is_storable": True, "standard_price": 50.0,
        })
        Quant = self.env["stock.quant"]
        Quant._update_available_quantity(p_a, self.warehouse.lot_stock_id, 1.0)
        Quant._update_available_quantity(p_b, self.warehouse.lot_stock_id, 1.0)
        Quant._update_available_quantity(p_c, self.warehouse.lot_stock_id, 1.0)

        wiz = self.env["zgil.abc.analysis.wizard"].create({
            "company_id": self.company.id,
            "warehouse_id": self.warehouse.id,
            "basis": "stock_value",
            "threshold_a_pct": 80.0,
            "threshold_b_pct": 95.0,
            "update_products": True,
        })
        wiz.action_recalculate()
        self.assertEqual(p_a.product_tmpl_id.zgil_abc_class, "A")
        self.assertEqual(p_b.product_tmpl_id.zgil_abc_class, "B")
        self.assertEqual(p_c.product_tmpl_id.zgil_abc_class, "C")

    def test_04_demand_forecast_generation(self):
        """F4: Demand forecast computes daily average, projected stock, and suggested replenishment."""
        self.env["stock.quant"]._update_available_quantity(self.product, self.warehouse.lot_stock_id, 50.0)
        cust_loc = self.env.ref("stock.stock_location_customers")
        move = self.env["stock.move"].create({
            "product_id": self.product.id,
            "product_uom_qty": 30.0,
            "product_uom": self.product.uom_id.id,
            "location_id": self.warehouse.lot_stock_id.id,
            "location_dest_id": cust_loc.id,
        })
        move._action_confirm()
        move.quantity = 30.0
        move.picked = True
        move._action_done()

        fc = self.env["zgil.demand.forecast"].create({
            "name": "Test Forecast",
            "company_id": self.company.id,
            "warehouse_id": self.warehouse.id,
            "history_days": 30,
            "horizon_days": 30,
            "safety_factor_pct": 0.0,
            "method": "moving_avg",
        })
        fc.action_generate_forecast()
        line = fc.line_ids.filtered(lambda l: l.product_id == self.product)
        self.assertTrue(line)
        self.assertAlmostEqual(line.avg_daily_demand, 1.0, places=2)
        self.assertAlmostEqual(line.forecasted_demand, 30.0, places=2)
