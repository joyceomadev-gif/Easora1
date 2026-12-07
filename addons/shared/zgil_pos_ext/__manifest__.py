# -*- coding: utf-8 -*-
{
    "name": "ZGIL POS Core Controls",
    "version": "19.0.1.0.0",
    "category": "Sales/Point of Sale",
    "summary": "Branch analytics, POS-18/34/40/42/61/69/71/73..80 supervisor controls, offline sync monitor, daily summary, and POS audit log",
    "license": "LGPL-3",
    "author": "ZGIL",
    "depends": [
        "point_of_sale",
        "pos_hr",
        "pos_discount",
        "loyalty",
        "stock_account",
        "product_expiry",
        "analytic",
    ],
    "data": [
        "security/zgil_pos_security.xml",
        "security/ir.model.access.csv",
        "views/pos_config_views.xml",
        "views/pos_session_views.xml",
        "views/zgil_pos_audit_log_views.xml",
        "views/zgil_pos_sync_log_views.xml",
        "views/zgil_pos_daily_summary_views.xml",
    ],
    "assets": {
        "point_of_sale._assets_pos": [
            "zgil_pos_ext/static/src/app/**/*",
        ],
    },
    "installable": True,
    "application": False,
}
