# -*- coding: utf-8 -*-
{
    "name": "ZGIL Fixed Asset Controls (Finance Pro)",
    "version": "19.0.1.0.0",
    "category": "Accounting/Accounting",
    "summary": "Asset transfer history (FA-10) and physical asset verification tick-list (FA-13)",
    "license": "LGPL-3",
    "author": "ZGIL",
    "depends": [
        "om_account_asset",
        "zgil_finance_ext",
    ],
    "data": [
        "security/zgil_asset_security.xml",
        "security/ir.model.access.csv",
        "views/zgil_asset_ext_views.xml",
    ],
    "installable": True,
    "application": False,
}
