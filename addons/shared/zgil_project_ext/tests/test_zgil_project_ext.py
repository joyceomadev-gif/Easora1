# -*- coding: utf-8 -*-
from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "zgil_project_ext")
class TestZgilProjectExt(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.project_mgr = cls.env["res.users"].create({
            "name": "Project Manager",
            "login": "zgil_proj_mgr",
            "email": "proj_mgr@zgil.test",
            "group_ids": [Command.set([
                cls.env.ref("base.group_user").id,
                cls.env.ref("project.group_project_manager").id,
            ])],
        })

    def test_01_prj03_numbering_and_prj25_eac_cost(self):
        """PRJ-03 & PRJ-25: Project gets PRJ/YYYY/XXXX code and computes EAC cost."""
        project = self.env["project.project"].create({
            "name": "Service Implementation",
            "zgil_avg_hourly_rate": 50.0,
        })
        self.assertTrue(project.zgil_code.startswith("PRJ/"))

        self.env["project.task"].create({
            "name": "Design Phase",
            "project_id": project.id,
            "allocated_hours": 20.0,
        })
        if project.account_id:
            self.env["account.analytic.line"].create({
                "name": "Vendor Expense",
                "account_id": project.account_id.id,
                "amount": -300.0,
            })
        project._compute_zgil_eac_cost()
        self.assertAlmostEqual(project.zgil_remaining_hours, 20.0, places=2)
        expected_eac = (300.0 if project.account_id else 0.0) + 20.0 * 50.0
        self.assertAlmostEqual(project.zgil_eac_cost, expected_eac, places=2)

    def test_02_prj35_change_request_tier_approval(self):
        """PRJ-35: Change request requires tier.validation when a tier definition exists."""
        Model = self.env["ir.model"]
        self.env["tier.definition"].create({
            "name": "Project CR Tier",
            "model_id": Model._get_id("zgil.project.change.request"),
            "review_type": "group",
            "reviewer_group_id": self.env.ref("project.group_project_manager").id,
            "company_id": self.company.id,
        })
        project = self.env["project.project"].create({"name": "CR Project"})
        cr = self.env["zgil.project.change.request"].create({
            "project_id": project.id,
            "scope_impact": "Add 2 additional integration endpoints",
            "budget_impact": 1500.0,
            "schedule_impact_days": 5,
        })
        cr.action_submit()
        with self.assertRaises(ValidationError):
            cr.action_approve()

        cr.with_user(self.project_mgr).validate_tier()
        cr.action_approve()
        self.assertEqual(cr.state, "approved")

    def test_03_prj39_closure_checklist_and_crm05_bant(self):
        """PRJ-39 & CRM-05: Open tasks block moving project to folded/Done stage; BANT computes score."""
        project = self.env["project.project"].create({"name": "Closure Gate Project"})
        task = self.env["project.task"].create({
            "name": "Open Deliverable",
            "project_id": project.id,
        })
        done_stage = self.env["project.project.stage"].create({
            "name": "Done",
            "fold": True,
        })
        with self.assertRaises(ValidationError):
            project.write({"stage_id": done_stage.id})

        task.write({"state": "1_done"})
        project.write({"stage_id": done_stage.id})
        self.assertEqual(project.stage_id, done_stage)

        lead = self.env["crm.lead"].create({
            "name": "Enterprise ERP Deal",
            "zgil_budget_confirmed": True,
            "zgil_authority": "CFO",
            "zgil_need": "Multi-branch accounting",
            "zgil_timeline": "Q1",
        })
        self.assertEqual(lead.zgil_bant_score, 4)
        self.project_mgr.zgil_sales_target = 50000.0
        self.assertAlmostEqual(self.project_mgr.zgil_sales_target, 50000.0, places=2)
