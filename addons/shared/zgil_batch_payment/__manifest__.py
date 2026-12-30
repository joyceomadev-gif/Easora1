# -*- coding: utf-8 -*-
{
    "name": "Easorar Batch Payments",
    "version": "19.0.1.0.0",
    "category": "Accounting/Accounting",
    "summary": "Group confirmed customer or vendor payments into batches for bank reconciliation",
    "license": "LGPL-3",
    "author": "Jetsoft",
    "depends": [
        "account",
    ],
    "data": [
        "security/zgil_batch_payment_security.xml",
        "security/ir.model.access.csv",
        "data/ir_sequence_data.xml",
        "views/zgil_batch_payment_views.xml",
    ],
    "installable": True,
    "application": False,
}
