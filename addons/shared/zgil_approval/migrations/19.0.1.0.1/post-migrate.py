# -*- coding: utf-8 -*-
from odoo import api, SUPERUSER_ID


def migrate(cr, version):
    """RR-m2/RR-B7: Backfill approval snapshots for already-validated stock.quant records."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    quants = env["stock.quant"].sudo().search([
        ("review_ids", "!=", False),
        ("zgil_approval_snapshot_set", "=", False),
    ])
    for quant in quants:
        if quant.validation_status == "validated":
            diff_value = abs(
                (quant.inventory_diff_quantity or 0.0) * (quant.product_id.standard_price or 0.0)
            )
            quant.write({
                "zgil_approved_diff_value": diff_value,
                "zgil_approved_qty": quant.inventory_quantity,
                "zgil_approval_snapshot_set": True,
            })
