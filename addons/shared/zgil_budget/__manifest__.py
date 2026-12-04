# -*- coding: utf-8 -*-
{
    "name": "ZGIL Budget Controls",
    "version": "19.0.1.0.0",
    "category": "Accounting/Budget",
    "summary": "CAPEX/OPEX classification, requisition precommitments, PO commitments, budget transfers, and overrun policies",
    "license": "LGPL-3",
    "author": "ZGIL",
    "depends": [
        "om_account_budget",
        "purchase_request",
        "purchase",
        "account",
        "analytic",
        "zgil_approval",
    ],
    "data": [
        "security/zgil_budget_security.xml",
        "security/ir.model.access.csv",
        "views/crossovered_budget_views.xml",
        "views/zgil_budget_transfer_views.xml",
        "views/purchase_views.xml",
    ],
    "installable": True,
    "application": False,
}
