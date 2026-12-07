# -*- coding: utf-8 -*-
{
    "name": "ZGIL Timesheet & Billing Controls",
    "version": "19.0.1.0.0",
    "category": "Services/Timesheets",
    "summary": "Mandatory task (TSR-03), max daily/weekly hours (TSR-05), weekend/holiday flag (TS-25), approval & lock date (TSR-07), and approved-only billing (TSR-10)",
    "license": "LGPL-3",
    "author": "ZGIL",
    "depends": [
        "hr_timesheet",
        "sale_timesheet",
        "hr_holidays",
        "zgil_approval",
    ],
    "data": [
        "views/account_analytic_line_views.xml",
        "views/res_config_settings_views.xml",
    ],
    "installable": True,
    "application": False,
}
