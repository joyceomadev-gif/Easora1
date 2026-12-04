# -*- coding: utf-8 -*-
from collections import defaultdict

from odoo import models
from odoo.addons.au_restrict_negative_stock.models.negative_stock_utils import (
    get_available_quantity,
    get_required_quantity,
    is_negative_stock_allowed,
    is_negative_stock_blocked,
    raise_negative_stock_error,
)
from odoo.addons.au_restrict_negative_stock.models.stock_move import (
    StockMove as AuRestrictStockMove,
)


class StockMove(models.Model):
    _inherit = "stock.move"

    def _is_offline_pos_sync_move(self):
        self.ensure_one()
        return bool(
            self.env.context.get("_zgil_server_pos_sync")
            and (self.picking_id.pos_order_id or self.picking_id.pos_session_id)
        )

    def _action_done(self, cancel_backorder=False):
        # 1. INV-34: Enforce negative-stock check on internal -> internal transfers
        internal_moves = self.filtered(
            lambda m: m.state != "cancel"
            and m.quantity > 0
            and m.picked
            and m.product_id.is_storable
            and m.location_id.usage == "internal"
            and m.location_dest_id.usage == "internal"
            and not is_negative_stock_allowed(m.product_id, m.location_id)
        )
        grouped = defaultdict(float)
        move_by_key = {}
        for move in internal_moves:
            key = (move.location_id.id, move.product_id.id)
            move_by_key[key] = move
            grouped[key] += get_required_quantity(move.quantity, move.product_uom, move.product_id.uom_id)
        for key, req_qty in grouped.items():
            move = move_by_key[key]
            avail_qty = get_available_quantity(move.product_id, move.location_id)
            if is_negative_stock_blocked(move.product_id, move.location_id, avail_qty, req_qty):
                raise_negative_stock_error(move.product_id, avail_qty, req_qty)

        # 2. Conflict C3: Offline POS sync moves must not crash _action_done(); log exception instead
        offline_pos_moves = self.filtered(
            lambda m: m.state != "cancel"
            and m.quantity > 0
            and m.picked
            and m.product_id.is_storable
            and m.location_id.usage == "internal"
            and m.location_dest_id.usage != "internal"
            and not is_negative_stock_allowed(m.product_id, m.location_id)
            and m._is_offline_pos_sync_move()
        )
        if not offline_pos_moves:
            return super()._action_done(cancel_backorder=cancel_backorder)

        ExceptionModel = self.env["zgil.negative.stock.exception"].sudo()
        for move in offline_pos_moves:
            req_qty = get_required_quantity(move.quantity, move.product_uom, move.product_id.uom_id)
            avail_qty = get_available_quantity(move.product_id, move.location_id)
            if is_negative_stock_blocked(move.product_id, move.location_id, avail_qty, req_qty):
                ExceptionModel.create({
                    "product_id": move.product_id.id,
                    "location_id": move.location_id.id,
                    "picking_id": move.picking_id.id,
                    "pos_order_id": move.picking_id.pos_order_id.id,
                    "move_id": move.id,
                    "available_qty": avail_qty,
                    "required_qty": req_qty,
                    "shortage_qty": max(0.0, req_qty - avail_qty),
                    "company_id": move.company_id.id,
                })

        other_moves = self - offline_pos_moves
        res = self.env["stock.move"]
        if other_moves:
            res |= super(StockMove, other_moves)._action_done(cancel_backorder=cancel_backorder)
        res |= super(AuRestrictStockMove, offline_pos_moves)._action_done(cancel_backorder=cancel_backorder)
        return res
