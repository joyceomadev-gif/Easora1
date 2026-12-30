# -*- coding: utf-8 -*-
from collections import defaultdict
from datetime import timedelta

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class ZgilDemandForecast(models.Model):
    _name = "zgil.demand.forecast"
    _description = "Demand Forecast Run"
    _order = "create_date desc, id desc"

    name = fields.Char(string="Forecast Reference", required=True, default=lambda self: _("Demand Forecast"))
    company_id = fields.Many2one("res.company", string="Company", required=True, default=lambda self: self.env.company)
    warehouse_id = fields.Many2one("stock.warehouse", string="Warehouse (Optional)")
    categ_id = fields.Many2one("product.category", string="Product Category (Optional)")
    history_days = fields.Integer(string="History Window (Days)", required=True, default=90)
    horizon_days = fields.Integer(string="Forecast Horizon (Days)", required=True, default=30)
    safety_factor_pct = fields.Float(string="Safety Buffer (%)", default=15.0)
    method = fields.Selection(
        [
            ("moving_avg", "Simple Moving Average"),
            ("weighted_moving_avg", "Weighted Moving Average (Recent 2x)"),
        ],
        string="Forecast Method",
        required=True,
        default="moving_avg",
    )
    computed_on = fields.Datetime(string="Generated On", readonly=True)
    line_ids = fields.One2many("zgil.demand.forecast.line", "forecast_id", string="Forecast Lines", readonly=True)

    def action_generate_forecast(self):
        self.ensure_one()
        if self.history_days < 1 or self.horizon_days < 1:
            raise UserError(_("History window and forecast horizon must be at least 1 day."))

        now = fields.Datetime.now()
        date_from = now - timedelta(days=self.history_days)
        midpoint = now - timedelta(days=max(1, self.history_days // 2))

        out_domain = [
            ("company_id", "=", self.company_id.id),
            ("state", "=", "done"),
            ("date", ">=", date_from),
            ("location_id.usage", "=", "internal"),
            ("location_dest_id.usage", "=", "customer"),
            ("product_id.is_storable", "=", True),
        ]
        if self.warehouse_id:
            out_domain.append(("location_id.warehouse_id", "=", self.warehouse_id.id))
        if self.categ_id:
            out_domain.append(("product_id.categ_id", "child_of", self.categ_id.id))

        done_moves = self.env["stock.move"].search(out_domain)
        older_qty = defaultdict(float)
        recent_qty = defaultdict(float)
        products = self.env["product.product"]

        for move in done_moves:
            p = move.product_id
            products |= p
            qty = move.product_uom._compute_quantity(move.quantity, p.uom_id) if move.product_uom != p.uom_id else move.quantity
            if move.date >= midpoint:
                recent_qty[p.id] += qty
            else:
                older_qty[p.id] += qty

        # Incoming confirmed open supply
        in_domain = [
            ("company_id", "=", self.company_id.id),
            ("state", "in", ("confirmed", "assigned", "waiting", "partially_available")),
            ("location_dest_id.usage", "=", "internal"),
            ("product_id", "in", products.ids),
        ]
        if self.warehouse_id:
            in_domain.append(("location_dest_id.warehouse_id", "=", self.warehouse_id.id))
        incoming_by_product = defaultdict(float)
        for m in self.env["stock.move"].search(in_domain):
            qty = m.product_uom._compute_quantity(m.product_uom_qty, m.product_id.uom_id) if m.product_uom != m.product_id.uom_id else m.product_uom_qty
            incoming_by_product[m.product_id.id] += qty

        self.line_ids.unlink()
        vals_list = []
        half_days = max(1, self.history_days / 2.0)
        buffer_mult = 1.0 + (self.safety_factor_pct or 0.0) / 100.0

        for product in products:
            total_hist = older_qty[product.id] + recent_qty[product.id]
            if self.method == "weighted_moving_avg":
                older_daily = older_qty[product.id] / half_days
                recent_daily = recent_qty[product.id] / half_days
                avg_daily = (older_daily + 2.0 * recent_daily) / 3.0
            else:
                avg_daily = total_hist / float(self.history_days)

            forecast_qty = avg_daily * float(self.horizon_days) * buffer_mult
            ctx = {"location": self.warehouse_id.lot_stock_id.id} if self.warehouse_id else {}
            on_hand = product.with_company(self.company_id).with_context(**ctx).qty_available
            incoming = incoming_by_product[product.id]
            projected = on_hand + incoming - forecast_qty
            suggested = max(0.0, -projected)

            vals_list.append({
                "forecast_id": self.id,
                "product_id": product.id,
                "categ_id": product.categ_id.id,
                "historical_qty": round(total_hist, 2),
                "avg_daily_demand": round(avg_daily, 4),
                "forecasted_demand": round(forecast_qty, 2),
                "on_hand_qty": round(on_hand, 2),
                "incoming_qty": round(incoming, 2),
                "projected_ending_qty": round(projected, 2),
                "suggested_replenish_qty": round(suggested, 2),
            })

        if vals_list:
            self.env["zgil.demand.forecast.line"].create(vals_list)
        self.computed_on = now
        return True

    def action_open_lines(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Forecast Lines: %s") % self.name,
            "res_model": "zgil.demand.forecast.line",
            "view_mode": "list,pivot,graph",
            "domain": [("forecast_id", "=", self.id)],
            "target": "current",
        }


class ZgilDemandForecastLine(models.Model):
    _name = "zgil.demand.forecast.line"
    _description = "Demand Forecast Line"
    _order = "suggested_replenish_qty desc, forecasted_demand desc, id"

    forecast_id = fields.Many2one("zgil.demand.forecast", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one(related="forecast_id.company_id", store=True)
    product_id = fields.Many2one("product.product", string="Product", required=True, readonly=True)
    categ_id = fields.Many2one("product.category", string="Category", readonly=True)
    historical_qty = fields.Float(string="Historical Outgoing Qty", readonly=True)
    avg_daily_demand = fields.Float(string="Avg Daily Demand", digits=(12, 4), readonly=True)
    forecasted_demand = fields.Float(string="Forecasted Demand", readonly=True)
    on_hand_qty = fields.Float(string="On Hand Qty", readonly=True)
    incoming_qty = fields.Float(string="Incoming Qty", readonly=True)
    projected_ending_qty = fields.Float(string="Projected Ending Qty", readonly=True)
    suggested_replenish_qty = fields.Float(string="Suggested Replenish Qty", readonly=True)
