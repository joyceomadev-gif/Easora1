# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class ProductTemplate(models.Model):
    _inherit = "product.template"

    zgil_abc_class = fields.Selection(
        [("A", "A - High Value"), ("B", "B - Medium Value"), ("C", "C - Low Value")],
        string="ABC Class",
        readonly=True,
        copy=False,
        help="Automatically populated when ABC Inventory Analysis is recalculated.",
    )


class ZgilAbcAnalysis(models.Model):
    _name = "zgil.abc.analysis"
    _description = "ABC Inventory Analysis"
    _order = "total_value desc, id"

    product_id = fields.Many2one("product.product", string="Product", required=True, readonly=True)
    categ_id = fields.Many2one("product.category", string="Product Category", readonly=True)
    warehouse_id = fields.Many2one("stock.warehouse", string="Warehouse", readonly=True)
    company_id = fields.Many2one("res.company", string="Company", required=True, readonly=True)
    basis = fields.Selection(
        [("stock_value", "Current Stock Value"), ("usage_value", "Historical Consumption Value")],
        string="Analysis Basis",
        required=True,
        readonly=True,
    )
    on_hand_qty = fields.Float(string="On Hand / Consumed Qty", readonly=True)
    unit_cost = fields.Float(string="Unit Cost", readonly=True)
    total_value = fields.Float(string="Total Value", readonly=True)
    value_share_pct = fields.Float(string="Value Share %", digits=(5, 2), readonly=True)
    cumulative_share_pct = fields.Float(string="Cumulative %", digits=(5, 2), readonly=True)
    abc_class = fields.Selection(
        [("A", "A"), ("B", "B"), ("C", "C")],
        string="ABC Class",
        required=True,
        readonly=True,
    )
    computed_on = fields.Datetime(string="Calculated On", readonly=True, default=fields.Datetime.now)


class ZgilAbcAnalysisWizard(models.TransientModel):
    _name = "zgil.abc.analysis.wizard"
    _description = "Recalculate ABC Inventory Analysis"

    company_id = fields.Many2one("res.company", string="Company", required=True, default=lambda self: self.env.company)
    warehouse_id = fields.Many2one("stock.warehouse", string="Warehouse (Optional)")
    basis = fields.Selection(
        [("stock_value", "Current Stock Value"), ("usage_value", "Historical Consumption Value")],
        string="Ranking Basis",
        required=True,
        default="stock_value",
    )
    lookback_days = fields.Integer(string="Lookback Days (Usage Basis)", default=365)
    threshold_a_pct = fields.Float(string="Class A Cumulative % Limit", default=80.0)
    threshold_b_pct = fields.Float(string="Class B Cumulative % Limit", default=95.0)
    update_products = fields.Boolean(string="Update ABC Class on Products", default=True)

    def action_recalculate(self):
        self.ensure_one()
        if not (0 < self.threshold_a_pct < self.threshold_b_pct <= 100):
            raise UserError(_("Thresholds must satisfy 0 < A% < B% <= 100."))

        company = self.company_id
        rows = []

        if self.basis == "stock_value":
            domain = [
                ("company_id", "=", company.id),
                ("location_id.usage", "=", "internal"),
                ("quantity", ">", 0),
                ("product_id.is_storable", "=", True),
            ]
            if self.warehouse_id:
                domain.append(("location_id.warehouse_id", "=", self.warehouse_id.id))
            quants = self.env["stock.quant"].search(domain)
            by_product = {}
            for q in quants:
                by_product[q.product_id] = by_product.get(q.product_id, 0.0) + q.quantity
            for product, qty in by_product.items():
                cost = product.with_company(company).standard_price or 0.0
                rows.append((product, qty, cost, qty * cost))
        else:
            date_from = fields.Datetime.now() - timedelta(days=max(1, self.lookback_days))
            domain = [
                ("company_id", "=", company.id),
                ("state", "=", "done"),
                ("date", ">=", date_from),
                ("location_id.usage", "=", "internal"),
                ("location_dest_id.usage", "=", "customer"),
                ("product_id.is_storable", "=", True),
            ]
            if self.warehouse_id:
                domain.append(("location_id.warehouse_id", "=", self.warehouse_id.id))
            moves = self.env["stock.move"].search(domain)
            by_product = {}
            for m in moves:
                by_product[m.product_id] = by_product.get(m.product_id, 0.0) + m.quantity
            for product, qty in by_product.items():
                cost = product.with_company(company).standard_price or 0.0
                rows.append((product, qty, cost, qty * cost))

        rows.sort(key=lambda r: r[3], reverse=True)
        grand_total = sum(r[3] for r in rows)

        Analysis = self.env["zgil.abc.analysis"]
        clear_domain = [("company_id", "=", company.id)]
        if self.warehouse_id:
            clear_domain.append(("warehouse_id", "=", self.warehouse_id.id))
        else:
            clear_domain.append(("warehouse_id", "=", False))
        Analysis.search(clear_domain).unlink()

        now = fields.Datetime.now()
        cumulative = 0.0
        vals_list = []
        for product, qty, cost, value in rows:
            share = (value / grand_total * 100.0) if grand_total > 0 else 0.0
            cumulative += share
            if cumulative <= self.threshold_a_pct or (share > 0 and cumulative - share == 0.0):
                abc_class = "A"
            elif cumulative <= self.threshold_b_pct:
                abc_class = "B"
            else:
                abc_class = "C"

            vals_list.append({
                "product_id": product.id,
                "categ_id": product.categ_id.id,
                "warehouse_id": self.warehouse_id.id if self.warehouse_id else False,
                "company_id": company.id,
                "basis": self.basis,
                "on_hand_qty": qty,
                "unit_cost": cost,
                "total_value": value,
                "value_share_pct": round(share, 2),
                "cumulative_share_pct": round(min(100.0, cumulative), 2),
                "abc_class": abc_class,
                "computed_on": now,
            })
            if self.update_products:
                product.product_tmpl_id.sudo().zgil_abc_class = abc_class

        if vals_list:
            Analysis.create(vals_list)

        return {
            "type": "ir.actions.act_window",
            "name": _("ABC Inventory Analysis"),
            "res_model": "zgil.abc.analysis",
            "view_mode": "list,pivot,graph",
            "domain": clear_domain,
            "target": "current",
        }
