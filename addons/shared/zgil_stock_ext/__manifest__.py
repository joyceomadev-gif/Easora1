# -*- coding: utf-8 -*-
{
    "name": "ZGIL Stock & Warehouse Controls",
    "version": "19.0.1.0.1",
    "category": "Inventory/Inventory",
    "summary": "Strict per-warehouse access, Goods in Transit, and internal/POS negative-stock controls",
    "license": "LGPL-3",
    "author": "ZGIL",
    "depends": [
        "stock",
        "stock_account",
        "point_of_sale",
        "au_restrict_negative_stock",
        "saas_client",
        "zgil_approval",
    ],
    "data": [
        "security/zgil_stock_security.xml",
        "security/ir.model.access.csv",
        "report/location_barcode_report.xml",
        "views/res_users_views.xml",
        "views/stock_location_views.xml",
        "views/stock_warehouse_orderpoint_views.xml",
        "views/goods_in_transit_views.xml",
        "views/zgil_negative_stock_exception_views.xml",
        "views/stock_picking_discrepancy_views.xml",
        "views/zgil_barcode_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "zgil_stock_ext/static/src/components/barcode_app/barcode_app.js",
            "zgil_stock_ext/static/src/components/barcode_app/barcode_app.xml",
        ],
    },
    "installable": True,
    "application": False,
    "post_init_hook": "post_init_seed_allowed_warehouses",
}
