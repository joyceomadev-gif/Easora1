# -*- coding: utf-8 -*-
from datetime import date

from odoo import Command, fields
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "zgil_budget")
class TestZgilBudget(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Isolate from any pre-existing purchase.request tier definitions in the test DB
        cls.env["tier.definition"].search([("model", "=", "purchase.request")]).write({"active": False})
        cls.company = cls.env.company
        cls.today = fields.Date.today()
        cls.year_start = date(cls.today.year, 1, 1)
        cls.year_end = date(cls.today.year, 12, 31)

        cls.expense_account = cls.env["account.account"].search(
            [("company_ids", "in", cls.company.id), ("account_type", "=", "expense")],
            limit=1,
        )
        if not cls.expense_account:
            cls.expense_account = cls.env["account.account"].create({
                "name": "Budget Test Expense",
                "code": "610900",
                "account_type": "expense",
                "company_ids": [Command.link(cls.company.id)],
            })

        cls.purchase_journal = cls.env["account.journal"].search(
            [("company_id", "=", cls.company.id), ("type", "=", "purchase")],
            limit=1,
        )
        if not cls.purchase_journal:
            cls.purchase_journal = cls.env["account.journal"].create({
                "name": "Budget Purchase Journal",
                "code": "BPUR",
                "type": "purchase",
                "company_id": cls.company.id,
            })

        cls.analytic_plan = cls.env["account.analytic.plan"].search([], limit=1)
        if not cls.analytic_plan:
            cls.analytic_plan = cls.env["account.analytic.plan"].create({"name": "Default Plan"})

        cls.analytic_opex = cls.env["account.analytic.account"].create({
            "name": "HQ Operations",
            "plan_id": cls.analytic_plan.id,
            "company_id": cls.company.id,
        })
        cls.analytic_capex = cls.env["account.analytic.account"].create({
            "name": "Warehouse Expansion Project",
            "plan_id": cls.analytic_plan.id,
            "company_id": cls.company.id,
        })

        cls.budget_post = cls.env["account.budget.post"].create({
            "name": "Operating & Capex Spend",
            "company_id": cls.company.id,
            "account_ids": [Command.set([cls.expense_account.id])],
        })

        cls.product = cls.env["product.product"].create({
            "name": "Budget Controlled Service",
            "type": "service",
            "standard_price": 1000.0,
            "list_price": 1500.0,
            "property_account_expense_id": cls.expense_account.id,
            "supplier_taxes_id": [Command.clear()],
        })

        cls.vendor = cls.env["res.partner"].create({
            "name": "Budget Test Vendor",
            "supplier_rank": 1,
        })

        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.company.id)], limit=1
        )
        cls.picking_type = cls.warehouse.in_type_id if cls.warehouse else cls.env["stock.picking.type"].search(
            [("code", "=", "incoming")], limit=1
        )

        cls.budget_approver = cls.env["res.users"].create({
            "name": "Budget Approver",
            "login": "zgil_budget_approver",
            "email": "budget_approver@zgil.test",
            "company_ids": [Command.set([cls.company.id])],
            "company_id": cls.company.id,
            "group_ids": [Command.set([
                cls.env.ref("zgil_budget.group_budget_approver").id,
                cls.env.ref("zgil_approval.group_approval_manager").id,
                cls.env.ref("account.group_account_manager").id,
            ])],
        })

    def _create_budget(self, name="OPEX Budget", budget_type="opex", analytic=None, planned=-10000.0, policy="warn"):
        analytic = analytic or self.analytic_opex
        budget = self.env["crossovered.budget"].create({
            "name": name,
            "budget_type": budget_type,
            "analytic_account_id": analytic.id,
            "overrun_policy": policy,
            "date_from": self.year_start,
            "date_to": self.year_end,
            "company_id": self.company.id,
            "crossovered_budget_line": [Command.create({
                "general_budget_id": self.budget_post.id,
                "analytic_account_id": analytic.id,
                "date_from": self.year_start,
                "date_to": self.year_end,
                "planned_amount": planned,
                "overrun_policy": policy,
            })],
        })
        budget.action_budget_confirm()
        budget.action_budget_validate()
        return budget

    def _create_pr(self, qty=3.0, cost=3000.0, analytic=None, approve=True):
        analytic = analytic or self.analytic_opex
        pr = self.env["purchase.request"].create({
            "picking_type_id": self.picking_type.id,
            "company_id": self.company.id,
            "date_start": self.today,
            "line_ids": [Command.create({
                "product_id": self.product.id,
                "product_qty": qty,
                "product_uom_id": self.product.uom_id.id,
                "estimated_cost": cost,
                "date_required": self.today,
                "analytic_distribution": {str(analytic.id): 100},
            })],
        })
        if approve:
            pr.button_to_approve()
            pr.button_approved()
        return pr

    def test_01_conflict_c11_requisition_to_po_to_bill_lifecycle(self):
        """Conflict C11: Spend moves PR (precommitted) -> PO (committed) -> Bill (practical) with zero double counting."""
        budget = self._create_budget(name="C11 OPEX", budget_type="opex", planned=-10000.0, policy="block")
        bline = budget.crossovered_budget_line[0]
        self.assertEqual(bline.budget_type, "opex")
        self.assertAlmostEqual(bline.available_amount, 10000.0)

        # 1. Approved PR -> precommitted = 3000, committed = 0, practical = 0, available = 7000
        pr = self._create_pr(qty=3.0, cost=3000.0, approve=True)
        bline.invalidate_recordset()
        self.assertAlmostEqual(bline.precommitted_amount, 3000.0)
        self.assertAlmostEqual(bline.committed_amount, 0.0)
        self.assertAlmostEqual(bline.practical_amount, 0.0)
        self.assertAlmostEqual(bline.available_amount, 7000.0)

        # 2. Convert PR line to PO & confirm -> precommitted drops to 0, committed = 3000, available stays 7000
        po = self.env["purchase.order"].create({
            "partner_id": self.vendor.id,
            "company_id": self.company.id,
            "order_line": [Command.create({
                "product_id": self.product.id,
                "product_qty": 3.0,
                "price_unit": 1000.0,
                "analytic_distribution": {str(self.analytic_opex.id): 100},
                "purchase_request_lines": [Command.link(pr.line_ids[0].id)],
            })],
        })
        po.button_confirm()
        bline.invalidate_recordset()
        self.assertAlmostEqual(bline.precommitted_amount, 0.0)
        self.assertAlmostEqual(bline.committed_amount, 3000.0)
        self.assertAlmostEqual(bline.practical_amount, 0.0)
        self.assertAlmostEqual(bline.available_amount, 7000.0)

        # 3. Post vendor bill linked to PO -> committed drops to 0, practical = -3000, available stays 7000
        bill = self.env["account.move"].create({
            "move_type": "in_invoice",
            "partner_id": self.vendor.id,
            "journal_id": self.purchase_journal.id,
            "company_id": self.company.id,
            "invoice_date": self.today,
            "date": self.today,
            "invoice_line_ids": [Command.create({
                "product_id": self.product.id,
                "purchase_line_id": po.order_line[0].id,
                "quantity": 3.0,
                "price_unit": 1000.0,
                "account_id": self.expense_account.id,
                "analytic_distribution": {str(self.analytic_opex.id): 100},
            })],
        })
        bill.action_post()
        bline.invalidate_recordset()
        self.assertAlmostEqual(bline.precommitted_amount, 0.0)
        self.assertAlmostEqual(bline.committed_amount, 0.0)
        self.assertAlmostEqual(abs(bline.practical_amount), 3000.0)
        self.assertAlmostEqual(bline.available_amount, 7000.0)

    def test_02_overrun_policies_all_four_modes(self):
        """BUD-14: Test none, warn, approval, and block overrun policies on PR & PO."""
        # 1. none: allows overrun silently
        self._create_budget(name="None Policy", analytic=self.analytic_opex, planned=-1000.0, policy="none")
        pr_none = self._create_pr(qty=2.0, cost=2000.0, analytic=self.analytic_opex, approve=True)
        self.assertEqual(pr_none.state, "approved")

        # 2. warn: logs chatter warning and allows overrun
        analytic_warn = self.env["account.analytic.account"].create({
            "name": "Warn Branch", "plan_id": self.analytic_plan.id, "company_id": self.company.id,
        })
        self._create_budget(name="Warn Policy", analytic=analytic_warn, planned=-1000.0, policy="warn")
        pr_warn = self._create_pr(qty=2.0, cost=2000.0, analytic=analytic_warn, approve=True)
        self.assertEqual(pr_warn.state, "approved")
        self.assertTrue(
            any("Budget Overrun Warning" in (m.body or "") for m in pr_warn.message_ids)
        )

        # 3. approval: blocks until manager sets zgil_budget_overrun_approved
        analytic_app = self.env["account.analytic.account"].create({
            "name": "Approval Branch", "plan_id": self.analytic_plan.id, "company_id": self.company.id,
        })
        self._create_budget(name="Approval Policy", analytic=analytic_app, planned=-1000.0, policy="approval")
        pr_app = self._create_pr(qty=2.0, cost=2000.0, analytic=analytic_app, approve=False)
        pr_app.button_to_approve()
        with self.assertRaises(ValidationError):
            pr_app.button_approved()
        pr_app.with_user(self.budget_approver).action_approve_budget_overrun()
        pr_app.button_approved()
        self.assertEqual(pr_app.state, "approved")

        # 4. block: hard blocks PO confirm too
        analytic_blk = self.env["account.analytic.account"].create({
            "name": "Block Branch", "plan_id": self.analytic_plan.id, "company_id": self.company.id,
        })
        self._create_budget(name="Block Policy", analytic=analytic_blk, planned=-1000.0, policy="block")
        po_blk = self.env["purchase.order"].create({
            "partner_id": self.vendor.id,
            "company_id": self.company.id,
            "order_line": [Command.create({
                "product_id": self.product.id,
                "product_qty": 2.0,
                "price_unit": 1000.0,
                "analytic_distribution": {str(analytic_blk.id): 100},
            })],
        })
        with self.assertRaises(ValidationError):
            po_blk.button_confirm()

    def test_03_budget_tier_approval_and_transfer(self):
        """BUD-07 & BUD-09: Budget tier validation and zgil.budget.transfer workflow."""
        Model = self.env["ir.model"]
        self.env["tier.definition"].create({
            "name": "Budget Approval Tier",
            "model_id": Model._get_id("crossovered.budget"),
            "review_type": "group",
            "reviewer_group_id": self.env.ref("zgil_budget.group_budget_approver").id,
            "company_id": self.company.id,
        })
        self.env["tier.definition"].create({
            "name": "Budget Transfer Tier",
            "model_id": Model._get_id("zgil.budget.transfer"),
            "review_type": "group",
            "reviewer_group_id": self.env.ref("zgil_budget.group_budget_approver").id,
            "company_id": self.company.id,
        })

        budget_capex = self.env["crossovered.budget"].create({
            "name": "CAPEX Expansion",
            "budget_type": "capex",
            "analytic_account_id": self.analytic_capex.id,
            "overrun_policy": "block",
            "date_from": self.year_start,
            "date_to": self.year_end,
            "company_id": self.company.id,
            "crossovered_budget_line": [
                Command.create({
                    "general_budget_id": self.budget_post.id,
                    "analytic_account_id": self.analytic_opex.id,
                    "date_from": self.year_start,
                    "date_to": self.year_end,
                    "planned_amount": -10000.0,
                }),
                Command.create({
                    "general_budget_id": self.budget_post.id,
                    "analytic_account_id": self.analytic_capex.id,
                    "date_from": self.year_start,
                    "date_to": self.year_end,
                    "planned_amount": -5000.0,
                }),
            ],
        })

        with self.assertRaises(ValidationError):
            budget_capex.action_budget_confirm()

        budget_capex.request_validation()
        budget_capex.with_user(self.budget_approver).validate_tier()
        budget_capex.action_budget_confirm()
        budget_capex.action_budget_validate()
        self.assertEqual(budget_capex.state, "validate")

        src_line, dst_line = budget_capex.crossovered_budget_line[0], budget_capex.crossovered_budget_line[1]
        transfer = self.env["zgil.budget.transfer"].create({
            "name": "TRF-001",
            "source_line_id": src_line.id,
            "dest_line_id": dst_line.id,
            "amount": 2500.0,
            "reason": "Reallocate OPEX surplus to CAPEX project",
            "company_id": self.company.id,
        })

        with self.assertRaises(ValidationError):
            transfer.action_transfer()

        transfer.request_validation()
        transfer.with_user(self.budget_approver).validate_tier()
        transfer.action_transfer()

        self.assertEqual(transfer.state, "done")
        self.assertAlmostEqual(src_line.planned_amount, -7500.0)
        self.assertAlmostEqual(dst_line.planned_amount, -7500.0)

    def test_09_bud06_budget_versioning(self):
        """BUD-06: Creating a new budget version clones lines and increments zgil_version."""
        budget = self.env["crossovered.budget"].create({
            "name": "FY26 Operating",
            "date_from": self.year_start,
            "date_to": self.year_end,
            "company_id": self.company.id,
            "crossovered_budget_line": [Command.create({
                "general_budget_id": self.budget_post.id,
                "analytic_account_id": self.analytic_opex.id,
                "date_from": self.year_start,
                "date_to": self.year_end,
                "planned_amount": -1000.0,
            })],
        })
        self.assertEqual(budget.zgil_version, 1)
        v2 = budget.action_create_new_version()
        self.assertEqual(v2.zgil_version, 2)
        self.assertEqual(v2.zgil_parent_budget_id, budget)
        self.assertEqual(v2.state, "draft")
        self.assertEqual(len(v2.crossovered_budget_line), 1)
