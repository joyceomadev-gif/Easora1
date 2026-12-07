# -*- coding: utf-8 -*-
from odoo import fields, models


class StockWarehouseOrderpoint(models.Model):
    _inherit = "stock.warehouse.orderpoint"

    zgil_suggested_surplus_wh_id = fields.Many2one(
        "stock.warehouse",
        string="Suggested Surplus Warehouse (INV-26)",
        readonly=True,
    )

    def action_suggest_surplus_source(self):
        """INV-26: Find warehouses in the same company with surplus on-hand stock."""
        Warehouse = self.env["stock.warehouse"].sudo()
        results = {}
        for rule in self:
            company = rule.company_id or self.env.company
            needed = max(0.0, (rule.product_max_qty or rule.product_min_qty or 1.0) - (rule.qty_on_hand or 0.0))
            candidates = Warehouse.search([
                ("company_id", "=", company.id),
                ("id", "!=", rule.warehouse_id.id),
            ])
            best_wh = Warehouse
            best_surplus = 0.0
            for wh in candidates:
                avail = rule.product_id.with_context(location=wh.lot_stock_id.id).qty_available
                other_min = sum(
                    self.sudo().search([
                        ("product_id", "=", rule.product_id.id),
                        ("warehouse_id", "=", wh.id),
                    ]).mapped("product_min_qty")
                )
                surplus = avail - other_min
                if surplus > best_surplus and surplus >= needed:
                    best_surplus = surplus
                    best_wh = wh
            rule.zgil_suggested_surplus_wh_id = best_wh.id if best_wh else False
            results[rule.id] = best_wh.id if best_wh else False
        return results
