# -*- coding: utf-8 -*-
from odoo import models


class PosOrder(models.Model):
    _inherit = "pos.order"

    def sync_from_ui(self, orders):
        # M-5: Strip any client-supplied bypass flags at the RPC boundary
        clean_ctx = {
            k: v
            for k, v in self.env.context.items()
            if k not in ("zgil_offline_pos_sync", "_zgil_server_pos_sync")
        }
        return super(PosOrder, self.with_context(clean_ctx)).sync_from_ui(orders)

    def _create_order_picking(self):
        return super(
            PosOrder, self.with_context(_zgil_server_pos_sync=True)
        )._create_order_picking()
