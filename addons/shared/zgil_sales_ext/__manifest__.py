# -*- coding: utf-8 -*-
{
    "name": "ZGIL Sales & POS Credit Controls",
    "version": "19.0.1.0.0",
    "category": "Sales/Sales",
    "summary": "Unified Sales Order and POS Customer Account credit-limit enforcement (AR-03, AR-04, POS-47)",
    "license": "LGPL-3",
    "author": "ZGIL",
    "depends": [
        "sale_management",
        "point_of_sale",
        "account",
        "zgil_approval",
    ],
    "data": [
        "security/ir.model.access.csv",
        "data/zgil_sales_tier_data.xml",
        "views/sale_order_views.xml",
        "views/zgil_credit_override_views.xml",
    ],
    "installable": True,
    "application": False,
}
