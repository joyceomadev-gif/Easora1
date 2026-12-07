# -*- coding: utf-8 -*-
from collections import defaultdict

from odoo import fields, models
from odoo.addons.au_restrict_negative_stock.models.negative_stock_utils import (
    get_available_quantity,
    get_required_quantity,
    is_negative_stock_allowed,
    is_negative_stock_blocked,
    raise_negative_stock_error,
)


class StockPicking(models.Model):
    _inherit = "stock.picking"

    zgil_discrepancy_reason = fields.Selection(
        [
            ("none", "None"),
            ("short", "Shortage"),
            ("over", "Overage"),
            ("damaged", "Damaged"),
        ],
        string="Discrepancy Reason",
        default="none",
        tracking=True,
        help="Transfer discrepancy classification recorded at receipt/validation (INV-20).",
    )
    zgil_discrepancy_notes = fields.Text(
        string="Discrepancy Notes",
        help="Detailed explanation of any transfer shortage, overage, or damage (INV-20).",
    )

    def button_validate(self):
        for picking in self.filtered(lambda p: p.picking_type_code == "internal"):
            source_location = picking.location_id
            grouped = defaultdict(float)
            product_by_key = {}
            for move in picking.move_ids.filtered(
                lambda m: m.state != "cancel"
                and m.quantity > 0
                and m.picked
                and m.product_id.is_storable
                and m.location_id.usage == "internal"
                and m.location_dest_id.usage == "internal"
                and not is_negative_stock_allowed(m.product_id, m.location_id)
            ):
                key = (move.product_id.id, move.location_id.id)
                product_by_key[key] = (move.product_id, move.location_id)
                grouped[key] += get_required_quantity(move.quantity, move.product_uom, move.product_id.uom_id)

            for key, req_qty in grouped.items():
                product, loc = product_by_key[key]
                avail_qty = get_available_quantity(product, loc)
                if is_negative_stock_blocked(product, loc, avail_qty, req_qty):
                    raise_negative_stock_error(product, avail_qty, req_qty)

        return super().button_validate()
