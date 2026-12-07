# -*- coding: utf-8 -*-
from datetime import datetime, time, timedelta

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError


class AccountAnalyticLine(models.Model):
    _inherit = "account.analytic.line"

    zgil_approval_state = fields.Selection(
        [
            ("draft", "Draft"),
            ("submitted", "Submitted"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        string="Timesheet Approval",
        default="draft",
        copy=False,
        index=True,
    )
    zgil_reopen_reason = fields.Text(
        string="Reopen / Rejection Reason",
        copy=False,
    )
    zgil_is_weekend_holiday = fields.Boolean(
        string="Weekend / Holiday",
        compute="_compute_zgil_is_weekend_holiday",
        store=True,
        help="Auto-flagged when the entry date falls on a non-working day or public holiday (TS-25).",
    )

    @api.depends("date", "employee_id", "employee_id.resource_calendar_id", "company_id.resource_calendar_id")
    def _compute_zgil_is_weekend_holiday(self):
        Leave = self.env["resource.calendar.leaves"].sudo()
        for line in self:
            if not line.date or not line.project_id:
                line.zgil_is_weekend_holiday = False
                continue
            cal = line.employee_id.resource_calendar_id or line.company_id.resource_calendar_id
            if not cal:
                line.zgil_is_weekend_holiday = line.date.weekday() >= 5
                continue
            work_days = {int(a.dayofweek) for a in cal.attendance_ids}
            if line.date.weekday() not in work_days:
                line.zgil_is_weekend_holiday = True
                continue
            day_start = datetime.combine(line.date, time.min)
            day_end = datetime.combine(line.date, time.max)
            domain = [
                ("calendar_id", "in", [False, cal.id]),
                ("date_from", "<=", day_end),
                ("date_to", ">=", day_start),
                ("resource_id", "=", False),
            ]
            if line.employee_id and line.employee_id.resource_id:
                domain = [
                    ("calendar_id", "in", [False, cal.id]),
                    ("date_from", "<=", day_end),
                    ("date_to", ">=", day_start),
                    "|",
                    ("resource_id", "=", False),
                    ("resource_id", "=", line.employee_id.resource_id.id),
                ]
            line.zgil_is_weekend_holiday = bool(Leave.search_count(domain))

    @api.constrains("project_id", "task_id")
    def _check_zgil_mandatory_task(self):
        for line in self:
            if line.project_id and not line.task_id:
                raise ValidationError(
                    _("A Task is mandatory when logging timesheet hours against a Project (TSR-03).")
                )

    @api.constrains("date", "unit_amount", "employee_id", "project_id")
    def _check_zgil_hours_and_lock(self):
        for line in self:
            if not line.project_id:
                continue
            company = line.company_id or self.env.company
            lock_date = company.zgil_timesheet_lock_date
            if lock_date and line.date and line.date <= lock_date:
                raise ValidationError(
                    _("Cannot log or modify timesheet on %s: locked on or before %s (TSR-07).")
                    % (line.date, lock_date)
                )
            if not line.employee_id or not line.date or (line.unit_amount or 0.0) <= 0.0:
                continue

            daily_max = company.zgil_timesheet_daily_max_hours or 0.0
            if daily_max > 0.0:
                day_lines = self.search([
                    ("employee_id", "=", line.employee_id.id),
                    ("project_id", "!=", False),
                    ("date", "=", line.date),
                ])
                day_total = sum(day_lines.mapped("unit_amount"))
                if day_total > daily_max:
                    raise ValidationError(
                        _("Daily hours (%.2f) for %s on %s exceed the limit of %.2f hours (TSR-05).")
                        % (day_total, line.employee_id.name, line.date, daily_max)
                    )

            weekly_max = company.zgil_timesheet_weekly_max_hours or 0.0
            if weekly_max > 0.0:
                week_start = line.date - timedelta(days=line.date.weekday())
                week_end = week_start + timedelta(days=6)
                week_lines = self.search([
                    ("employee_id", "=", line.employee_id.id),
                    ("project_id", "!=", False),
                    ("date", ">=", week_start),
                    ("date", "<=", week_end),
                ])
                week_total = sum(week_lines.mapped("unit_amount"))
                if week_total > weekly_max:
                    raise ValidationError(
                        _("Weekly hours (%.2f) for %s (%s to %s) exceed the limit of %.2f hours (TSR-05).")
                        % (week_total, line.employee_id.name, week_start, week_end, weekly_max)
                    )

    def _is_timesheet_approver(self):
        return (
            self.env.su
            or self.env.user.has_group("hr_timesheet.group_timesheet_manager")
            or self.env.user.has_group("zgil_approval.group_approval_manager")
            or self.env.user.has_group("base.group_system")
        )

    def action_submit_timesheet(self):
        self.write({"zgil_approval_state": "submitted"})
        return True

    def action_approve_timesheet(self):
        if not self._is_timesheet_approver():
            raise AccessError(_("Only a Timesheet Manager or Approval Manager can approve timesheets."))
        self.write({"zgil_approval_state": "approved"})
        if self.mapped("so_line"):
            self.mapped("so_line").sudo()._compute_qty_delivered()
        return True

    def action_reject_timesheet(self, reason=""):
        if not self._is_timesheet_approver():
            raise AccessError(_("Only a Timesheet Manager or Approval Manager can reject timesheets."))
        for line in self:
            line.write({
                "zgil_approval_state": "rejected",
                "zgil_reopen_reason": (reason or line.zgil_reopen_reason or "").strip(),
            })
        return True

    def action_reopen_timesheet(self, reason=""):
        for line in self:
            final_reason = (reason or line.zgil_reopen_reason or "").strip()
            if not final_reason:
                raise ValidationError(_("Please provide a Reopen Reason before reopening an approved/rejected timesheet."))
            line.write({
                "zgil_approval_state": "draft",
                "zgil_reopen_reason": final_reason,
            })
        if self.mapped("so_line"):
            self.mapped("so_line").sudo()._compute_qty_delivered()
        return True

    def write(self, vals):
        protected = {"unit_amount", "date", "task_id", "project_id"}
        if any(k in vals for k in protected) and vals.get("zgil_approval_state") != "draft":
            locked = self.filtered(lambda l: l.project_id and l.zgil_approval_state == "approved")
            if locked and not self.env.su:
                raise ValidationError(
                    _("Approved timesheet lines cannot be modified directly. Reopen with a reason first.")
                )
        return super().write(vals)
