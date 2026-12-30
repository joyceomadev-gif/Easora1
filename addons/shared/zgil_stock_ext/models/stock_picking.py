# -*- coding: utf-8 -*-
from collections import defaultdict

from odoo import Command, api, fields, models, _
from odoo.exceptions import UserError
from odoo.addons.au_restrict_negative_stock.models.negative_stock_utils import (
    get_available_quantity,
    get_required_quantity,
    is_negative_stock_allowed,
    is_negative_stock_blocked,
    raise_negative_stock_error,
)


class StockPicking(models.Model):
    _inherit = "stock.picking"

    zgil_discrepancy_reason = fields.Selection(
        [
            ("none", "None"),
            ("short", "Shortage"),
            ("over", "Overage"),
            ("damaged", "Damaged"),
        ],
        string="Discrepancy Reason",
        default="none",
        tracking=True,
        help="Transfer discrepancy classification recorded at receipt/validation (INV-20).",
    )
    zgil_discrepancy_notes = fields.Text(
        string="Discrepancy Notes",
        help="Detailed explanation of any transfer shortage, overage, or damage (INV-20).",
    )

    def button_validate(self):
        for picking in self.filtered(lambda p: p.picking_type_code == "internal"):
            source_location = picking.location_id
            grouped = defaultdict(float)
            product_by_key = {}
            for move in picking.move_ids.filtered(
                lambda m: m.state != "cancel"
                and m.quantity > 0
                and m.picked
                and m.product_id.is_storable
                and m.location_id.usage == "internal"
                and m.location_dest_id.usage == "internal"
                and not is_negative_stock_allowed(m.product_id, m.location_id)
            ):
                key = (move.product_id.id, move.location_id.id)
                product_by_key[key] = (move.product_id, move.location_id)
                grouped[key] += get_required_quantity(move.quantity, move.product_uom, move.product_id.uom_id)

            for key, req_qty in grouped.items():
                product, loc = product_by_key[key]
                avail_qty = get_available_quantity(product, loc)
                if is_negative_stock_blocked(product, loc, avail_qty, req_qty):
                    raise_negative_stock_error(product, avail_qty, req_qty)

        # F1: Check destination location storage capacity (warn or block)
        for picking in self:
            by_dest = defaultdict(lambda: [0.0, 0.0])
            for move in picking.move_ids.filtered(
                lambda m: m.state != "cancel"
                and m.quantity > 0
                and m.picked
                and m.product_id.is_storable
                and m.location_dest_id.usage == "internal"
                and m.location_dest_id.zgil_enforce_capacity != "none"
            ):
                qty = get_required_quantity(move.quantity, move.product_uom, move.product_id.uom_id)
                wt = qty * (move.product_id.weight or 0.0)
                by_dest[move.location_dest_id][0] += qty
                by_dest[move.location_dest_id][1] += wt
            for dest_loc, (inc_qty, inc_wt) in by_dest.items():
                dest_loc._zgil_check_capacity(inc_qty, inc_wt, picking=picking)

        return super().button_validate()

    # ------------------------------------------------------------------
    # F2 & F6: Warehouse Barcode Operations RPC (respects ir.rule, no sudo)
    # ------------------------------------------------------------------
    @api.model
    def zgil_barcode_lookup(self, code):
        """Resolve a barcode to a picking, location, product, or lot."""
        barcode = (code or "").strip()
        if not barcode:
            raise UserError(_("Please enter or scan a barcode."))

        # 1. Picking by name
        picking = self.search([("name", "=", barcode)], limit=1)
        if picking:
            return {"type": "picking", "data": picking._zgil_barcode_serialize()}

        # 2. Location by barcode (F2)
        loc_data = self.env["stock.location"].zgil_lookup_by_barcode(barcode)
        if loc_data:
            return {"type": "location", "data": loc_data}

        # 3. Product by barcode or internal reference
        product = self.env["product.product"].search([
            "|", ("barcode", "=", barcode), ("default_code", "=", barcode),
        ], limit=1)
        if product:
            return {
                "type": "product",
                "data": {
                    "id": product.id,
                    "name": product.display_name,
                    "barcode": product.barcode or "",
                    "default_code": product.default_code or "",
                    "tracking": product.tracking,
                    "uom": product.uom_id.name or "",
                    "qty_available": product.qty_available,
                },
            }

        # 4. Lot / Serial by name
        lot = self.env["stock.lot"].search([("name", "=", barcode)], limit=1)
        if lot:
            return {
                "type": "lot",
                "data": {
                    "id": lot.id,
                    "name": lot.name,
                    "product_id": lot.product_id.id,
                    "product_name": lot.product_id.display_name,
                },
            }

        return {"type": "not_found", "code": barcode}

    def _zgil_barcode_serialize(self):
        self.ensure_one()
        return {
            "id": self.id,
            "name": self.name,
            "state": self.state,
            "picking_type_code": self.picking_type_code,
            "picking_type_name": self.picking_type_id.name,
            "location_id": self.location_id.id,
            "location_name": self.location_id.complete_name,
            "location_dest_id": self.location_dest_id.id,
            "location_dest_name": self.location_dest_id.complete_name,
            "partner_name": self.partner_id.name or "",
            "lines": [
                {
                    "move_id": m.id,
                    "product_id": m.product_id.id,
                    "product_name": m.product_id.display_name,
                    "product_barcode": m.product_id.barcode or m.product_id.default_code or "",
                    "demand": m.product_uom_qty,
                    "quantity": m.quantity,
                    "uom": m.product_uom.name or "",
                    "picked": bool(m.picked),
                }
                for m in self.move_ids.filtered(lambda mv: mv.state != "cancel")
            ],
        }

    def zgil_barcode_scan_product(self, product_barcode, qty=1.0, lot_name=None):
        """Increment done quantity for a scanned product on this picking."""
        self.ensure_one()
        if self.state in ("done", "cancel"):
            raise UserError(_("Transfer %s is already %s.") % (self.name, self.state))
        code = (product_barcode or "").strip()
        product = self.env["product.product"].search([
            "|", ("barcode", "=", code), ("default_code", "=", code),
        ], limit=1)
        if not product:
            raise UserError(_("No product found with barcode or code '%s'.") % code)

        move = self.move_ids.filtered(lambda m: m.state != "cancel" and m.product_id == product)[:1]
        if not move:
            raise UserError(_("Product %s is not on transfer %s.") % (product.display_name, self.name))

        new_qty = (move.quantity or 0.0) + float(qty or 1.0)
        move.write({"quantity": new_qty, "picked": True})
        if lot_name and product.tracking != "none":
            lot = self.env["stock.lot"].search([
                ("name", "=", lot_name.strip()),
                ("product_id", "=", product.id),
                ("company_id", "=", self.company_id.id),
            ], limit=1)
            if not lot and self.picking_type_code == "incoming":
                lot = self.env["stock.lot"].create({
                    "name": lot_name.strip(),
                    "product_id": product.id,
                    "company_id": self.company_id.id,
                })
            if lot and move.move_line_ids:
                move.move_line_ids[-1].lot_id = lot.id
        return self._zgil_barcode_serialize()

    @api.model
    def zgil_barcode_create_internal_transfer(self, src_loc_id, dest_loc_id, lines):
        """Create and optionally confirm an internal transfer from barcode scans."""
        src = self.env["stock.location"].browse(src_loc_id)
        dest = self.env["stock.location"].browse(dest_loc_id)
        if not src.exists() or not dest.exists():
            raise UserError(_("Both source and destination locations are required."))
        if not lines:
            raise UserError(_("Scan at least one product before creating the transfer."))
        wh = src.warehouse_id or dest.warehouse_id
        if not wh:
            raise UserError(_("Could not determine a warehouse for the selected locations."))
        picking = self.create({
            "picking_type_id": wh.int_type_id.id,
            "location_id": src.id,
            "location_dest_id": dest.id,
            "origin": _("Barcode Scanner"),
            "move_ids": [
                Command.create({
                    "product_id": int(line["product_id"]),
                    "product_uom_qty": float(line["qty"]),
                    "product_uom": self.env["product.product"].browse(int(line["product_id"])).uom_id.id,
                    "location_id": src.id,
                    "location_dest_id": dest.id,
                    "quantity": float(line["qty"]),
                    "picked": True,
                })
                for line in lines
            ],
        })
        picking.action_confirm()
        return picking._zgil_barcode_serialize()

    def zgil_barcode_validate(self):
        """Validate this picking via the normal button_validate() pipeline (enforces all controls)."""
        self.ensure_one()
        res = self.button_validate()
        if isinstance(res, dict):
            return {"action": res, "data": self._zgil_barcode_serialize()}
        return {"action": False, "data": self._zgil_barcode_serialize()}
