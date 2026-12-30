# -*- coding: utf-8 -*-
from odoo import Command, fields, models, _
from odoo.exceptions import UserError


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

    def action_create_surplus_transfer(self):
        """INV-26: Create a draft internal transfer from the suggested surplus warehouse."""
        self.ensure_one()
        if not self.zgil_suggested_surplus_wh_id:
            self.action_suggest_surplus_source()
        if not self.zgil_suggested_surplus_wh_id:
            raise UserError(
                _("No warehouse in %s currently has enough surplus stock to replenish %s.")
                % (self.company_id.name, self.product_id.display_name)
            )
        surplus_wh = self.zgil_suggested_surplus_wh_id
        needed = max(0.0, (self.product_max_qty or self.product_min_qty or 1.0) - (self.qty_on_hand or 0.0))
        if needed <= 0.0:
            raise UserError(_("No replenishment quantity is currently needed for %s.") % self.product_id.display_name)

        picking_type = self.warehouse_id.int_type_id or surplus_wh.int_type_id
        picking = self.env["stock.picking"].create({
            "picking_type_id": picking_type.id,
            "location_id": surplus_wh.lot_stock_id.id,
            "location_dest_id": self.location_id.id,
            "origin": _("Multi-Site Replenishment (%s)") % (self.name or self.product_id.display_name),
            "move_ids": [Command.create({
                "product_id": self.product_id.id,
                "product_uom_qty": needed,
                "product_uom": self.product_id.uom_id.id,
                "location_id": surplus_wh.lot_stock_id.id,
                "location_dest_id": self.location_id.id,
            })],
        })
        return {
            "type": "ir.actions.act_window",
            "name": _("Surplus Transfer Request"),
            "res_model": "stock.picking",
            "res_id": picking.id,
            "view_mode": "form",
            "target": "current",
        }
