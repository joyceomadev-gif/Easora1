# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class ProjectProject(models.Model):
    _inherit = "project.project"

    zgil_code = fields.Char(
        string="Project Code",
        readonly=True,
        copy=False,
        default="New",
        index=True,
        help="Auto-generated project code PRJ/YYYY/XXXX (PRJ-03).",
    )
    zgil_avg_hourly_rate = fields.Float(
        string="Avg Hourly Rate",
        default=0.0,
        help="Average hourly cost rate used for EAC cost forecasting (PRJ-25).",
    )
    zgil_actual_cost = fields.Float(
        string="Actual Cost",
        compute="_compute_zgil_eac_cost",
    )
    zgil_remaining_hours = fields.Float(
        string="Remaining Hours",
        compute="_compute_zgil_eac_cost",
    )
    zgil_eac_cost = fields.Float(
        string="EAC Cost",
        compute="_compute_zgil_eac_cost",
        help="Estimate at Completion: Actual Cost + (Remaining Hours * Avg Hourly Rate) (PRJ-25).",
    )
    zgil_closure_override = fields.Boolean(
        string="Closure Checklist Override",
        copy=False,
        help="Allows closing project even if open tasks, unapproved timesheets, or unbilled time exist (PRJ-39).",
    )

    @api.model_create_multi
    def create(self, vals_list):
        seq = self.env["ir.sequence"]
        for vals in vals_list:
            if not vals.get("zgil_code") or vals.get("zgil_code") == "New":
                vals["zgil_code"] = seq.next_by_code("zgil.project.code") or "New"
        return super().create(vals_list)

    @api.depends("zgil_avg_hourly_rate", "task_ids.allocated_hours", "task_ids.state")
    def _compute_zgil_eac_cost(self):
        AnalyticLine = self.env["account.analytic.line"].sudo()
        Task = self.env["project.task"].sudo()
        for project in self:
            actual_cost = 0.0
            if project.account_id:
                lines = AnalyticLine.search([
                    ("account_id", "=", project.account_id.id),
                    ("amount", "<", 0.0),
                ])
                actual_cost = sum(-l.amount for l in lines)

            tasks = Task.search([
                ("project_id", "=", project.id),
                ("state", "not in", ("1_done", "1_canceled")),
            ])
            rem_hours = 0.0
            for task in tasks:
                eff = getattr(task, "effective_hours", 0.0) or 0.0
                rem_hours += max(0.0, (task.allocated_hours or 0.0) - eff)

            project.zgil_actual_cost = actual_cost
            project.zgil_remaining_hours = rem_hours
            project.zgil_eac_cost = actual_cost + (rem_hours * (project.zgil_avg_hourly_rate or 0.0))

    def _check_zgil_closure_checklist(self):
        Task = self.env["project.task"].sudo()
        AnalyticLine = self.env["account.analytic.line"].sudo()
        has_ts_approval = "zgil_approval_state" in AnalyticLine._fields
        has_ts_invoice = "timesheet_invoice_id" in AnalyticLine._fields
        for project in self:
            if project.zgil_closure_override:
                continue
            open_tasks = Task.search_count([
                ("project_id", "=", project.id),
                ("state", "not in", ("1_done", "1_canceled")),
            ])
            if open_tasks:
                raise ValidationError(
                    _("Cannot close project '%s': %s open task(s) remain (PRJ-39).")
                    % (project.name, open_tasks)
                )
            if has_ts_approval:
                unapproved = AnalyticLine.search_count([
                    ("project_id", "=", project.id),
                    ("zgil_approval_state", "!=", "approved"),
                ])
                if unapproved:
                    raise ValidationError(
                        _("Cannot close project '%s': %s unapproved timesheet line(s) remain (PRJ-39).")
                        % (project.name, unapproved)
                    )
            if has_ts_invoice and getattr(project, "allow_billable", False):
                unbilled = AnalyticLine.search_count([
                    ("project_id", "=", project.id),
                    ("so_line", "!=", False),
                    ("unit_amount", ">", 0.0),
                    ("timesheet_invoice_id", "=", False),
                ])
                if unbilled:
                    raise ValidationError(
                        _("Cannot close project '%s': %s unbilled timesheet line(s) remain (PRJ-39).")
                        % (project.name, unbilled)
                    )

    def write(self, vals):
        if "stage_id" in vals and vals["stage_id"]:
            stage = self.env["project.project.stage"].browse(vals["stage_id"])
            stage_name = (stage.name or "").strip().lower()
            if stage.fold or stage_name in ("done", "closed", "cancelled", "canceled"):
                self._check_zgil_closure_checklist()
        return super().write(vals)
