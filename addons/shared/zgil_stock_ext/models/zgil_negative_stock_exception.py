# -*- coding: utf-8 -*-
from odoo import fields, models


class ZgilNegativeStockException(models.Model):
    _name = "zgil.negative.stock.exception"
    _description = "Offline POS Negative Stock Exception"
    _order = "create_date desc, id desc"

    product_id = fields.Many2one("product.product", string="Product", required=True, index=True)
    location_id = fields.Many2one("stock.location", string="Source Location", required=True, index=True)
    picking_id = fields.Many2one("stock.picking", string="Picking", ondelete="set null")
    pos_order_id = fields.Many2one("pos.order", string="POS Order", ondelete="set null")
    move_id = fields.Many2one("stock.move", string="Stock Move", ondelete="set null")
    available_qty = fields.Float(string="Available Qty", digits="Product Unit of Measure")
    required_qty = fields.Float(string="Required Qty", digits="Product Unit of Measure")
    shortage_qty = fields.Float(string="Shortage Qty", digits="Product Unit of Measure")
    state = fields.Selection(
        [("open", "Open"), ("resolved", "Resolved")],
        string="Status",
        default="open",
        required=True,
    )
    company_id = fields.Many2one("res.company", string="Company", default=lambda self: self.env.company)

    def action_mark_resolved(self):
        self.write({"state": "resolved"})
