# -*- coding: utf-8 -*-
{
    "name": "ZGIL Unified Approval Engine",
    "version": "19.0.1.0.0",
    "category": "Approvals",
    "summary": "Unified multi-tier approval hooks, SoD groups, and Authorization History",
    "license": "LGPL-3",
    "author": "ZGIL",
    "depends": [
        "base_tier_validation",
        "account_move_tier_validation",
        "purchase_tier_validation",
        "sale_tier_validation",
        "stock",
        "account",
        "purchase_request",
    ],
    "data": [
        "security/zgil_approval_security.xml",
        "security/ir.model.access.csv",
        "data/zgil_approval_data.xml",
        "views/tier_review_views.xml",
        "views/res_config_settings_views.xml",
    ],
    "installable": True,
    "application": False,
}
