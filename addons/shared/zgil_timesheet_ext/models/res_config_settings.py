# -*- coding: utf-8 -*-
from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    zgil_timesheet_daily_max_hours = fields.Float(
        string="Max Daily Timesheet Hours",
        default=12.0,
        help="Maximum hours an employee may log per day (0 = unlimited) (TSR-05).",
    )
    zgil_timesheet_weekly_max_hours = fields.Float(
        string="Max Weekly Timesheet Hours",
        default=60.0,
        help="Maximum hours an employee may log per ISO week (0 = unlimited) (TSR-05).",
    )
    zgil_timesheet_lock_date = fields.Date(
        string="Timesheet Lock Date",
        help="Timesheet entries on or before this date cannot be created or edited (TSR-07).",
    )


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    zgil_timesheet_daily_max_hours = fields.Float(
        related="company_id.zgil_timesheet_daily_max_hours",
        readonly=False,
    )
    zgil_timesheet_weekly_max_hours = fields.Float(
        related="company_id.zgil_timesheet_weekly_max_hours",
        readonly=False,
    )
    zgil_timesheet_lock_date = fields.Date(
        related="company_id.zgil_timesheet_lock_date",
        readonly=False,
    )
