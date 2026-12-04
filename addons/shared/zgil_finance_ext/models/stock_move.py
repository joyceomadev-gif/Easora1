# -*- coding: utf-8 -*-
from odoo import models


class StockMove(models.Model):
    _inherit = "stock.move"

    def _get_account_move_line_vals(self):
        vals_list = super()._get_account_move_line_vals()
        wh = (
            self.warehouse_id
            or self.picking_id.picking_type_id.warehouse_id
            or self.location_dest_id.warehouse_id
            or self.location_id.warehouse_id
        )
        if wh and wh.analytic_distribution:
            for vals in vals_list:
                if not vals.get("analytic_distribution"):
                    vals["analytic_distribution"] = dict(wh.analytic_distribution)
        return vals_list
