# -*- coding: utf-8 -*-
{
    "name": "ZGIL Purchase & Requisition Controls",
    "version": "19.0.1.0.0",
    "category": "Inventory/Purchase",
    "summary": "Requisition multi-warehouse stock warnings, confirmed PO revision lock, cancel reason, scorecard, outstanding qty, and delivery schedule notes (PRC-01, PRC-03, PRC-07, PRC-09, PRC-10, PRC-12, PRC-15)",
    "license": "LGPL-3",
    "author": "ZGIL",
    "depends": [
        "purchase",
        "purchase_stock",
        "purchase_request",
    ],
    "data": [
        "security/ir.model.access.csv",
        "views/purchase_request_views.xml",
        "views/purchase_order_views.xml",
        "views/zgil_supplier_scorecard_views.xml",
    ],
    "installable": True,
    "application": False,
}
