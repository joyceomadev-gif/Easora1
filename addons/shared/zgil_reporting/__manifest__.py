# -*- coding: utf-8 -*-
{
    "name": "ZGIL Management & Stock Ageing Reporting",
    "version": "19.0.1.0.0",
    "category": "Accounting/Reporting",
    "summary": "Stock ageing analysis (INV-35), consolidated cash position (CSH-12), and management KPI dashboard (RPT-20)",
    "license": "LGPL-3",
    "author": "ZGIL",
    "depends": [
        "account",
        "stock",
        "point_of_sale",
        "mis_builder",
        "bi_sql_editor",
        "report_xlsx",
        "om_dynamic_reports",
    ],
    "data": [
        "security/zgil_reporting_security.xml",
        "security/ir.model.access.csv",
        "views/zgil_stock_ageing_views.xml",
        "views/zgil_cash_position_views.xml",
        "views/zgil_management_dashboard_views.xml",
        "views/zgil_financial_ratios_views.xml",
    ],
    "installable": True,
    "application": False,
}
