# -*- coding: utf-8 -*-
from datetime import date

from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "zgil_timesheet_ext")
class TestZgilTimesheetExt(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.ts_mgr = cls.env["res.users"].create({
            "name": "Timesheet Manager",
            "login": "zgil_ts_mgr",
            "email": "ts_mgr@zgil.test",
            "group_ids": [Command.set([
                cls.env.ref("base.group_user").id,
                cls.env.ref("hr_timesheet.group_timesheet_manager").id,
            ])],
        })
        cls.employee = cls.env["hr.employee"].create({
            "name": "Consultant One",
            "company_id": cls.company.id,
        })
        cls.project = cls.env["project.project"].create({
            "name": "TS Control Project",
            "allow_timesheets": True,
            "company_id": cls.company.id,
        })
        cls.task = cls.env["project.task"].create({
            "name": "TS Task 1",
            "project_id": cls.project.id,
        })

    def test_01_tsr03_mandatory_task_and_tsr05_max_hours(self):
        """TSR-03 & TSR-05: Task is mandatory on project timesheets; daily/weekly max hours enforced."""
        work_monday = date(2026, 12, 7)  # Monday
        with self.assertRaises(ValidationError):
            self.env["account.analytic.line"].create({
                "name": "Missing task",
                "project_id": self.project.id,
                "employee_id": self.employee.id,
                "date": work_monday,
                "unit_amount": 2.0,
            })

        self.company.zgil_timesheet_daily_max_hours = 8.0
        with self.assertRaises(ValidationError):
            self.env["account.analytic.line"].create({
                "name": "Over daily limit",
                "project_id": self.project.id,
                "task_id": self.task.id,
                "employee_id": self.employee.id,
                "date": work_monday,
                "unit_amount": 10.0,
            })

    def test_02_ts25_weekend_flag_and_tsr07_lock_date(self):
        """TS-25 & TSR-07: Weekend entry auto-flagged; entries on/before lock date blocked."""
        saturday = date(2026, 12, 5)
        ts = self.env["account.analytic.line"].create({
            "name": "Weekend support",
            "project_id": self.project.id,
            "task_id": self.task.id,
            "employee_id": self.employee.id,
            "date": saturday,
            "unit_amount": 3.0,
        })
        self.assertTrue(ts.zgil_is_weekend_holiday)

        self.company.zgil_timesheet_lock_date = date(2026, 12, 6)
        with self.assertRaises(ValidationError):
            self.env["account.analytic.line"].create({
                "name": "Locked entry",
                "project_id": self.project.id,
                "task_id": self.task.id,
                "employee_id": self.employee.id,
                "date": date(2026, 12, 4),
                "unit_amount": 2.0,
            })

    def test_03_tsr10_approved_only_billing(self):
        """TSR-10: sale.order.line qty_delivered counts only approved timesheet lines."""
        partner = self.env["res.partner"].create({"name": "TS Billing Client"})
        service_prod = self.env["product.product"].create({
            "name": "Consulting Hour",
            "type": "service",
            "service_policy": "delivered_timesheet",
            "list_price": 100.0,
        })
        so = self.env["sale.order"].create({
            "partner_id": partner.id,
            "order_line": [Command.create({
                "product_id": service_prod.id,
                "product_uom_qty": 10.0,
                "price_unit": 100.0,
            })],
        })
        so.action_confirm()
        sol = so.order_line[0]

        ts = self.env["account.analytic.line"].create({
            "name": "Billable work",
            "project_id": self.project.id,
            "task_id": self.task.id,
            "employee_id": self.employee.id,
            "so_line": sol.id,
            "date": date(2026, 12, 8),
            "unit_amount": 4.0,
        })
        sol._compute_qty_delivered()
        self.assertAlmostEqual(sol.qty_delivered, 0.0, places=2)

        ts.action_submit_timesheet()
        ts.with_user(self.ts_mgr).action_approve_timesheet()
        sol._compute_qty_delivered()
        self.assertAlmostEqual(sol.qty_delivered, 4.0, places=2)
