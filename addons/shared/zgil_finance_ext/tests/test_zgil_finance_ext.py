# -*- coding: utf-8 -*-
from odoo import Command, fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "zgil_finance_ext")
class TestZgilFinanceExt(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company

        # Ensure core accounts exist
        cls.expense_acc = cls.env["account.account"].search(
            [("company_ids", "in", cls.company.id), ("account_type", "=", "expense")], limit=1
        ) or cls.env["account.account"].create({
            "name": "Finance Test Expense",
            "code": "500100",
            "account_type": "expense",
            "company_ids": [Command.link(cls.company.id)],
        })
        cls.payable_acc = cls.env["account.account"].search(
            [("company_ids", "in", cls.company.id), ("account_type", "=", "liability_payable")], limit=1
        ) or cls.env["account.account"].create({
            "name": "Finance Test Payable",
            "code": "210100",
            "account_type": "liability_payable",
            "reconcile": True,
            "company_ids": [Command.link(cls.company.id)],
        })
        cls.stock_val_acc = cls.env["account.account"].create({
            "name": "Test Stock Valuation",
            "code": "140900",
            "account_type": "asset_current",
            "company_ids": [Command.link(cls.company.id)],
        })
        cls.stock_in_acc = cls.env["account.account"].create({
            "name": "Test Stock Input",
            "code": "140910",
            "account_type": "asset_current",
            "reconcile": True,
            "company_ids": [Command.link(cls.company.id)],
        })
        cls.stock_out_acc = cls.env["account.account"].create({
            "name": "Test Stock Output",
            "code": "140920",
            "account_type": "asset_current",
            "reconcile": True,
            "company_ids": [Command.link(cls.company.id)],
        })

        cls.purchase_journal = cls.env["account.journal"].search(
            [("company_id", "=", cls.company.id), ("type", "=", "purchase")], limit=1
        ) or cls.env["account.journal"].create({
            "name": "Vendor Bills",
            "code": "TBILL",
            "type": "purchase",
            "default_account_id": cls.expense_acc.id,
            "company_id": cls.company.id,
        })
        cls.general_journal = cls.env["account.journal"].search(
            [("company_id", "=", cls.company.id), ("type", "=", "general")], limit=1
        ) or cls.env["account.journal"].create({
            "name": "Miscellaneous",
            "code": "TMISC",
            "type": "general",
            "company_id": cls.company.id,
        })
        cls.bank_journal = cls.env["account.journal"].search(
            [("company_id", "=", cls.company.id), ("type", "=", "bank")], limit=1
        ) or cls.env["account.journal"].create({
            "name": "Test Bank",
            "code": "TBNK",
            "type": "bank",
            "company_id": cls.company.id,
        })

        cls.analytic_plan = cls.env["account.analytic.plan"].search([], limit=1) or cls.env["account.analytic.plan"].create({
            "name": "Branches",
        })
        cls.branch_analytic = cls.env["account.analytic.account"].create({
            "name": "Abuja Branch",
            "plan_id": cls.analytic_plan.id,
            "company_id": cls.company.id,
        })

        cls.warehouse = cls.env["stock.warehouse"].search([("company_id", "=", cls.company.id)], limit=1)
        cls.warehouse.branch_analytic_account_id = cls.branch_analytic.id

        cls.categ_auto = cls.env["product.category"].create({
            "name": "Automated Valuation Category",
            "property_cost_method": "fifo",
            "property_valuation": "real_time",
            "property_stock_journal": cls.general_journal.id,
            "property_stock_valuation_account_id": cls.stock_val_acc.id,
        })
        cls.env.ref("stock.stock_location_suppliers").valuation_account_id = cls.stock_in_acc.id

        cls.storable_product = cls.env["product.product"].create({
            "name": "Stockable PO Item",
            "type": "consu",
            "is_storable": True,
            "categ_id": cls.categ_auto.id,
            "standard_price": 100.0,
            "list_price": 150.0,
            "property_account_expense_id": cls.expense_acc.id,
        })
        cls.service_product = cls.env["product.product"].create({
            "name": "Consulting Service",
            "type": "service",
            "is_storable": False,
            "standard_price": 200.0,
            "list_price": 200.0,
            "property_account_expense_id": cls.expense_acc.id,
        })
        cls.vendor = cls.env["res.partner"].create({
            "name": "Lagos Supplier Ltd",
            "supplier_rank": 1,
            "property_account_payable_id": cls.payable_acc.id,
        })

        cls.account_user = cls.env["res.users"].create({
            "name": "Accountant User",
            "login": "zgil_fin_user",
            "email": "fin_user@zgil.test",
            "group_ids": [Command.set([cls.env.ref("account.group_account_user").id])],
        })
        cls.account_manager = cls.env["res.users"].create({
            "name": "Accounting Manager",
            "login": "zgil_fin_mgr",
            "email": "fin_mgr@zgil.test",
            "group_ids": [Command.set([cls.env.ref("account.group_account_manager").id])],
        })

    def _create_po_and_receive(self, product, ordered_qty, received_qty):
        po = self.env["purchase.order"].create({
            "partner_id": self.vendor.id,
            "order_line": [Command.create({
                "product_id": product.id,
                "product_qty": ordered_qty,
                "price_unit": 100.0,
            })],
        })
        po.button_confirm()
        if received_qty > 0 and po.picking_ids:
            picking = po.picking_ids[0]
            for move in picking.move_ids:
                move.quantity = received_qty
                move.picked = True
            picking.with_context(skip_backorder=True).button_validate()
        return po

    def test_01_three_way_matching_modes_and_service_exemption(self):
        """AP-02: payment_hold posts & blocks payment until released; block_post blocks post; services stay 2-way."""
        self.company.zgil_three_way_match_mode = "payment_hold"
        po = self._create_po_and_receive(self.storable_product, ordered_qty=10.0, received_qty=4.0)
        po_line = po.order_line[0]

        # Bill for 6 > 4 received -> mismatch
        bill = self.env["account.move"].create({
            "move_type": "in_invoice",
            "partner_id": self.vendor.id,
            "journal_id": self.purchase_journal.id,
            "invoice_date": fields.Date.today(),
            "invoice_line_ids": [Command.create({
                "product_id": self.storable_product.id,
                "purchase_line_id": po_line.id,
                "quantity": 6.0,
                "price_unit": 100.0,
                "account_id": self.expense_acc.id,
            })],
        })
        self.assertEqual(bill.zgil_match_status, "mismatch")
        bill.action_post()
        self.assertEqual(bill.state, "posted")
        self.assertTrue(bill.zgil_payment_hold)

        # Payment registration blocked while zgil_payment_hold is True
        reg = self.env["account.payment.register"].with_context(
            active_model="account.move", active_ids=bill.ids
        ).create({"journal_id": self.bank_journal.id})
        with self.assertRaises(ValidationError):
            reg._create_payments()

        # Non-manager cannot release hold
        with self.assertRaises(AccessError):
            bill.with_user(self.account_user).action_release_payment_hold()

        # Manager releases hold -> payment succeeds
        bill.with_user(self.account_manager).action_release_payment_hold()
        self.assertFalse(bill.zgil_payment_hold)
        payments = reg._create_payments()
        self.assertTrue(payments)

        # block_post mode blocks posting on mismatch
        self.company.zgil_three_way_match_mode = "block_post"
        po2 = self._create_po_and_receive(self.storable_product, ordered_qty=5.0, received_qty=2.0)
        bill2 = self.env["account.move"].create({
            "move_type": "in_invoice",
            "partner_id": self.vendor.id,
            "journal_id": self.purchase_journal.id,
            "invoice_date": fields.Date.today(),
            "invoice_line_ids": [Command.create({
                "product_id": self.storable_product.id,
                "purchase_line_id": po2.order_line[0].id,
                "quantity": 5.0,
                "price_unit": 100.0,
                "account_id": self.expense_acc.id,
            })],
        })
        self.assertEqual(bill2.zgil_match_status, "mismatch")
        with self.assertRaises(ValidationError):
            bill2.action_post()

        # Service product stays 2-way (na) even in block_post mode
        po_svc = self._create_po_and_receive(self.service_product, ordered_qty=3.0, received_qty=0.0)
        bill_svc = self.env["account.move"].create({
            "move_type": "in_invoice",
            "partner_id": self.vendor.id,
            "journal_id": self.purchase_journal.id,
            "invoice_date": fields.Date.today(),
            "invoice_line_ids": [Command.create({
                "product_id": self.service_product.id,
                "purchase_line_id": po_svc.order_line[0].id,
                "quantity": 3.0,
                "price_unit": 200.0,
                "account_id": self.expense_acc.id,
            })],
        })
        self.assertEqual(bill_svc.zgil_match_status, "na")
        bill_svc.action_post()
        self.assertEqual(bill_svc.state, "posted")

    def test_02_stock_valuation_analytic_inheritance(self):
        """ANA-09: Branch analytic distribution propagates to stock valuation account.move.line."""
        po = self._create_po_and_receive(self.storable_product, ordered_qty=3.0, received_qty=3.0)
        picking = po.picking_ids[0]
        move = picking.move_ids[0]
        expected_dist = {str(self.branch_analytic.id): 100}
        self.assertTrue(move.account_move_id)
        for aml in move.account_move_id.line_ids:
            self.assertEqual(aml.analytic_distribution, expected_dist)

    def test_03_valuation_vs_gl_reconciliation_check(self):
        """INT-07: Valuation-vs-GL check shows 0 variance after automated receipt and flags manual GL posting."""
        self._create_po_and_receive(self.storable_product, ordered_qty=2.0, received_qty=2.0)

        chk = self.env["zgil.valuation.gl.check"].create({"company_id": self.company.id})
        row = chk.line_ids.filtered(lambda l: l.account_id == self.stock_val_acc)
        self.assertTrue(row)
        self.assertFalse(row.has_variance)
        self.assertAlmostEqual(row.variance, 0.0, places=2)

        # Post manual adjustment directly to stock_val_acc -> variance flagged
        manual_move = self.env["account.move"].create({
            "move_type": "entry",
            "journal_id": self.general_journal.id,
            "date": fields.Date.today(),
            "line_ids": [
                Command.create({"account_id": self.stock_val_acc.id, "debit": 500.0, "credit": 0.0}),
                Command.create({"account_id": self.expense_acc.id, "debit": 0.0, "credit": 500.0}),
            ],
        })
        manual_move.action_post()

        chk.action_refresh()
        row = chk.line_ids.filtered(lambda l: l.account_id == self.stock_val_acc)
        self.assertTrue(row.has_variance)
        self.assertAlmostEqual(row.variance, -500.0, places=2)

    def test_04_l10n_ng_wht_bill_credit_note_partial_payment(self):
        """AP-14: Nigerian company with l10n_ng CoA + WHT tax on bill, credit note, and partial payment."""
        ng_country = self.env.ref("base.ng")
        ngn = self.env.ref("base.NGN")
        ngn.active = True
        ng_company = self.env["res.company"].create({
            "name": "NG Finance Test Co",
            "country_id": ng_country.id,
            "currency_id": ngn.id,
        })
        self.env.user.write({"company_ids": [Command.link(ng_company.id)], "company_id": ng_company.id})
        self.env["account.chart.template"].with_company(ng_company).try_loading(
            "ng", company=ng_company, install_demo=False
        )

        ng_env = self.env(context=dict(self.env.context, allowed_company_ids=[ng_company.id]))
        purchase_j = ng_env["account.journal"].with_company(ng_company).search(
            [("company_id", "=", ng_company.id), ("type", "=", "purchase")], limit=1
        )
        bank_j = ng_env["account.journal"].with_company(ng_company).search(
            [("company_id", "=", ng_company.id), ("type", "=", "bank")], limit=1
        )
        exp_acc = ng_env["account.account"].with_company(ng_company).search(
            [("company_ids", "in", ng_company.id), ("account_type", "=", "expense")], limit=1
        )
        wht_tax = ng_env["account.tax"].with_company(ng_company).create({
            "name": "WHT 5% (Nigeria)",
            "amount": -5.0,
            "amount_type": "percent",
            "type_tax_use": "purchase",
            "company_id": ng_company.id,
        })
        ng_vendor = ng_env["res.partner"].create({"name": "Abuja Vendor", "supplier_rank": 1})

        # Vendor bill 1000 - 5% WHT = 950
        bill = ng_env["account.move"].with_company(ng_company).create({
            "move_type": "in_invoice",
            "partner_id": ng_vendor.id,
            "journal_id": purchase_j.id,
            "invoice_date": fields.Date.today(),
            "invoice_line_ids": [Command.create({
                "name": "Advisory",
                "quantity": 1.0,
                "price_unit": 1000.0,
                "account_id": exp_acc.id,
                "tax_ids": [Command.set([wht_tax.id])],
            })],
        })
        bill.action_post()
        self.assertAlmostEqual(bill.amount_total, 950.0, places=2)

        # Vendor credit note 200 - 5% WHT = 190
        credit_note = ng_env["account.move"].with_company(ng_company).create({
            "move_type": "in_refund",
            "partner_id": ng_vendor.id,
            "journal_id": purchase_j.id,
            "invoice_date": fields.Date.today(),
            "invoice_line_ids": [Command.create({
                "name": "Advisory Credit",
                "quantity": 1.0,
                "price_unit": 200.0,
                "account_id": exp_acc.id,
                "tax_ids": [Command.set([wht_tax.id])],
            })],
        })
        credit_note.action_post()
        self.assertAlmostEqual(credit_note.amount_total, 190.0, places=2)

        # Partial payment of 400 -> residual 550
        reg = ng_env["account.payment.register"].with_company(ng_company).with_context(
            active_model="account.move", active_ids=bill.ids
        ).create({"journal_id": bank_j.id, "amount": 400.0})
        reg._create_payments()
        self.assertAlmostEqual(bill.amount_residual, 550.0, places=2)

    def test_05_three_way_tolerance_advance_po_and_wht_certificate(self):
        """AP-04 (tolerance %), AP-12 (advance PO link), and TAX-04 (WHT cert sequence + PDF)."""
        # AP-04: 5% qty & 5% price tolerance
        self.company.write({
            "zgil_three_way_match_mode": "payment_hold",
            "zgil_match_qty_tolerance_pct": 5.0,
            "zgil_match_price_tolerance_pct": 5.0,
        })
        po = self._create_po_and_receive(self.storable_product, ordered_qty=100.0, received_qty=100.0)
        # 104 qty (+4% <= 5%) and 104 price (+4% <= 5%) -> ok
        bill_ok = self.env["account.move"].create({
            "move_type": "in_invoice",
            "partner_id": self.vendor.id,
            "journal_id": self.purchase_journal.id,
            "invoice_date": fields.Date.today(),
            "invoice_line_ids": [Command.create({
                "product_id": self.storable_product.id,
                "purchase_line_id": po.order_line[0].id,
                "quantity": 104.0,
                "price_unit": 104.0,
                "account_id": self.expense_acc.id,
            })],
        })
        self.assertEqual(bill_ok.zgil_match_status, "ok")

        # 110 qty (+10% > 5%) -> mismatch
        bill_bad = self.env["account.move"].create({
            "move_type": "in_invoice",
            "partner_id": self.vendor.id,
            "journal_id": self.purchase_journal.id,
            "invoice_date": fields.Date.today(),
            "invoice_line_ids": [Command.create({
                "product_id": self.storable_product.id,
                "purchase_line_id": po.order_line[0].id,
                "quantity": 110.0,
                "price_unit": 100.0,
                "account_id": self.expense_acc.id,
            })],
        })
        self.assertEqual(bill_bad.zgil_match_status, "mismatch")

        # AP-12: Supplier advance payment linked to PO
        adv_pay = self.env["account.payment"].create({
            "payment_type": "outbound",
            "partner_type": "supplier",
            "partner_id": self.vendor.id,
            "amount": 2500.0,
            "journal_id": self.bank_journal.id,
            "zgil_purchase_id": po.id,
            "zgil_wht_rate": 5.0,
        })
        self.assertEqual(po.zgil_advance_payment_count, 1)
        self.assertEqual(po.action_view_zgil_advance_payments()["res_model"], "account.payment")

        # TAX-04: WHT certificate number + QWeb PDF render
        self.vendor.vat = "NG-TIN-123456"
        action = adv_pay.action_generate_wht_certificate()
        self.assertTrue(adv_pay.zgil_wht_cert_number.startswith("WHT/"))
        self.assertTrue(action)
        html_bytes, _ = self.env["ir.actions.report"]._render_qweb_html(
            "zgil_finance_ext.action_report_zgil_wht_certificate_payment", adv_pay.ids
        )
        self.assertIn(adv_pay.zgil_wht_cert_number.encode(), html_bytes)
        self.assertIn(b"NG-TIN-123456", html_bytes)
        pdf_bytes, _ = self.env["ir.actions.report"]._render_qweb_pdf(
            "zgil_finance_ext.action_report_zgil_wht_certificate_payment", adv_pay.ids
        )
        self.assertTrue(len(pdf_bytes) > 0)

        # RR-M5: Manual payment with arbitrary memo linked via zgil_purchase_id to a held bill is blocked
        po_hold = self._create_po_and_receive(self.storable_product, ordered_qty=10.0, received_qty=5.0)
        held_bill = self.env["account.move"].create({
            "move_type": "in_invoice",
            "partner_id": self.vendor.id,
            "journal_id": self.purchase_journal.id,
            "invoice_date": fields.Date.today(),
            "invoice_line_ids": [Command.create({
                "product_id": self.storable_product.id,
                "purchase_line_id": po_hold.order_line[0].id,
                "quantity": 10.0,
                "price_unit": 100.0,
                "account_id": self.expense_acc.id,
            })],
        })
        held_bill.action_post()
        self.assertTrue(held_bill.zgil_payment_hold)
        manual_pay = self.env["account.payment"].create({
            "payment_type": "outbound",
            "partner_type": "supplier",
            "partner_id": self.vendor.id,
            "amount": 500.0,
            "journal_id": self.bank_journal.id,
            "memo": "UNRELATED-MEMO-999",
            "zgil_purchase_id": po_hold.id,
        })
        with self.assertRaises(ValidationError):
            manual_pay.action_post()

        # RR-M7: Unlinked manual payment (no PO link, no reconciled_bill_ids) to held supplier is also blocked
        unlinked_pay = self.env["account.payment"].create({
            "payment_type": "outbound",
            "partner_type": "supplier",
            "partner_id": self.vendor.id,
            "amount": 300.0,
            "journal_id": self.bank_journal.id,
            "memo": "UNLINKED-MANUAL-CASH-OUT",
        })
        with self.assertRaises(ValidationError):
            unlinked_pay.action_post()
