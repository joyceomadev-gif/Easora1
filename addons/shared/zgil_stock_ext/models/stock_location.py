# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class StockLocation(models.Model):
    _inherit = "stock.location"

    zgil_is_quarantine = fields.Boolean(
        string="Is Quarantine Location",
        default=False,
        help="Designates this internal location for holding damaged, rejected, or unverified stock.",
    )
    zgil_enforce_capacity = fields.Selection(
        [
            ("none", "No Limit"),
            ("warn", "Warn Only"),
            ("block", "Block Move"),
        ],
        string="Capacity Enforcement",
        default="none",
        help="Control incoming moves that exceed this location's max quantity or max weight.",
    )
    zgil_max_qty = fields.Float(
        string="Max Quantity (Units)",
        digits="Product Unit of Measure",
        default=0.0,
        help="Maximum total on-hand units allowed in this location (0 = unlimited).",
    )
    zgil_max_weight = fields.Float(
        string="Max Weight (kg)",
        digits="Stock Weight",
        default=0.0,
        help="Maximum total on-hand weight in kg allowed in this location (0 = unlimited).",
    )
    zgil_current_qty = fields.Float(
        string="Current Qty",
        compute="_compute_zgil_capacity",
        digits="Product Unit of Measure",
    )
    zgil_current_weight = fields.Float(
        string="Current Weight (kg)",
        compute="_compute_zgil_capacity",
        digits="Stock Weight",
    )
    zgil_capacity_pct = fields.Float(
        string="Capacity %",
        compute="_compute_zgil_capacity",
        digits=(5, 1),
        help="Highest utilization percentage between max quantity and max weight.",
    )

    @api.depends("zgil_max_qty", "zgil_max_weight", "quant_ids.quantity", "quant_ids.product_id.weight")
    def _compute_zgil_capacity(self):
        Quant = self.env["stock.quant"]
        for loc in self:
            if loc.usage != "internal":
                loc.zgil_current_qty = 0.0
                loc.zgil_current_weight = 0.0
                loc.zgil_capacity_pct = 0.0
                continue
            quants = Quant.search([("location_id", "=", loc.id), ("quantity", ">", 0)])
            cur_qty = sum(quants.mapped("quantity"))
            cur_wt = sum((q.quantity or 0.0) * (q.product_id.weight or 0.0) for q in quants)
            loc.zgil_current_qty = cur_qty
            loc.zgil_current_weight = cur_wt
            qty_pct = (cur_qty / loc.zgil_max_qty * 100.0) if loc.zgil_max_qty > 0 else 0.0
            wt_pct = (cur_wt / loc.zgil_max_weight * 100.0) if loc.zgil_max_weight > 0 else 0.0
            loc.zgil_capacity_pct = round(max(qty_pct, wt_pct), 1)

    @api.model
    def zgil_lookup_by_barcode(self, barcode):
        """F2: Resolve a location barcode and return metadata, capacity, and on-hand stock."""
        code = (barcode or "").strip()
        if not code:
            raise UserError(_("Please enter or scan a barcode."))
        loc = self.search([("barcode", "=", code)], limit=1)
        if not loc:
            return False
        quants = self.env["stock.quant"].search([
            ("location_id", "=", loc.id),
            ("quantity", ">", 0),
        ])
        return {
            "id": loc.id,
            "name": loc.name,
            "complete_name": loc.complete_name,
            "barcode": loc.barcode,
            "usage": loc.usage,
            "warehouse_id": loc.warehouse_id.id if loc.warehouse_id else False,
            "warehouse_name": loc.warehouse_id.name if loc.warehouse_id else "",
            "enforce_capacity": loc.zgil_enforce_capacity,
            "max_qty": loc.zgil_max_qty,
            "max_weight": loc.zgil_max_weight,
            "current_qty": loc.zgil_current_qty,
            "current_weight": loc.zgil_current_weight,
            "capacity_pct": loc.zgil_capacity_pct,
            "quants": [
                {
                    "id": q.id,
                    "product_id": q.product_id.id,
                    "product_name": q.product_id.display_name,
                    "product_barcode": q.product_id.barcode or "",
                    "lot_name": q.lot_id.name if q.lot_id else "",
                    "quantity": q.quantity,
                    "reserved_quantity": q.reserved_quantity,
                    "uom": q.product_uom_id.name or "",
                }
                for q in quants
            ],
        }

    def _zgil_check_capacity(self, incoming_qty, incoming_weight, picking=None):
        """F1: Check if adding incoming_qty/weight exceeds configured capacity."""
        self.ensure_one()
        if self.usage != "internal" or self.zgil_enforce_capacity == "none":
            return None
        projected_qty = self.zgil_current_qty + incoming_qty
        projected_wt = self.zgil_current_weight + incoming_weight
        issues = []
        if self.zgil_max_qty > 0 and projected_qty > self.zgil_max_qty + 1e-6:
            issues.append(
                _("quantity %.2f exceeds max %.2f (current %.2f + incoming %.2f)")
                % (projected_qty, self.zgil_max_qty, self.zgil_current_qty, incoming_qty)
            )
        if self.zgil_max_weight > 0 and projected_wt > self.zgil_max_weight + 1e-6:
            issues.append(
                _("weight %.2f kg exceeds max %.2f kg (current %.2f + incoming %.2f)")
                % (projected_wt, self.zgil_max_weight, self.zgil_current_weight, incoming_weight)
            )
        if not issues:
            return None
        msg = _("Location capacity exceeded for %s: %s.") % (self.complete_name, "; ".join(issues))
        if self.zgil_enforce_capacity == "block":
            raise UserError(msg)
        if self.zgil_enforce_capacity == "warn" and picking:
            picking.message_post(body=msg, subtype_xmlid="mail.mt_note")
        return msg
