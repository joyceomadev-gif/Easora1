# -*- coding: utf-8 -*-
from odoo import api, fields, models, _


class PurchaseRequestLine(models.Model):
    _inherit = "purchase.request.line"

    other_warehouse_stock_qty = fields.Float(
        string="Other Warehouse Stock",
        digits="Product Unit of Measure",
        compute="_compute_other_warehouse_stock",
    )
    stock_warning_msg = fields.Char(
        string="Stock Warning",
        compute="_compute_other_warehouse_stock",
    )

    @api.depends("product_id", "request_id.picking_type_id.warehouse_id", "company_id")
    def _compute_other_warehouse_stock(self):
        Warehouse = self.env["stock.warehouse"].sudo()
        for line in self:
            if not line.product_id or not line.product_id.is_storable:
                line.other_warehouse_stock_qty = 0.0
                line.stock_warning_msg = False
                continue

            req_wh = line.request_id.picking_type_id.warehouse_id
            company = line.company_id or self.env.company
            other_whs = Warehouse.search([
                ("company_id", "=", company.id),
                ("id", "!=", req_wh.id if req_wh else 0),
            ])
            total_other = 0.0
            parts = []
            for wh in other_whs:
                prod_wh = line.product_id.sudo().with_context(location=wh.lot_stock_id.id)
                on_hand = prod_wh.qty_available
                forecast = prod_wh.virtual_available
                if on_hand > 0 or forecast > 0:
                    total_other += on_hand
                    parts.append(f"{wh.code or wh.name}: {on_hand:.2f} on-hand ({forecast:.2f} forecast)")

            line.other_warehouse_stock_qty = total_other
            if parts:
                line.stock_warning_msg = _("Available in other warehouses: %s") % "; ".join(parts)
            else:
                line.stock_warning_msg = False
