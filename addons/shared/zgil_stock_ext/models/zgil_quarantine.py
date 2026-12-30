# -*- coding: utf-8 -*-
from odoo import Command, api, fields, models, _
from odoo.exceptions import UserError


class ZgilQuarantineRecord(models.Model):
    _name = "zgil.quarantine.record"
    _description = "Stock Quarantine Hold"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "create_date desc, id desc"

    name = fields.Char(string="Reference", required=True, copy=False, readonly=True, default=lambda self: _("New"))
    company_id = fields.Many2one("res.company", string="Company", required=True, default=lambda self: self.env.company)
    warehouse_id = fields.Many2one("stock.warehouse", string="Warehouse", required=True, tracking=True)
    product_id = fields.Many2one("product.product", string="Product", required=True, tracking=True)
    lot_id = fields.Many2one("stock.lot", string="Lot/Serial", domain="[('product_id', '=', product_id)]")
    quantity = fields.Float(string="Quantity", digits="Product Unit of Measure", required=True, default=1.0, tracking=True)
    product_uom_id = fields.Many2one(related="product_id.uom_id", string="UoM")
    source_location_id = fields.Many2one(
        "stock.location",
        string="Source Location",
        required=True,
        domain="[('usage', '=', 'internal')]",
    )
    quarantine_location_id = fields.Many2one(
        "stock.location",
        string="Quarantine Location",
        required=True,
        domain="[('usage', '=', 'internal')]",
    )
    release_location_id = fields.Many2one(
        "stock.location",
        string="Release Destination",
        domain="[('usage', '=', 'internal')]",
    )
    picking_id = fields.Many2one("stock.picking", string="Origin Transfer / Receipt")
    transfer_picking_id = fields.Many2one("stock.picking", string="Quarantine / Disposition Transfer", readonly=True)
    reason = fields.Selection(
        [
            ("damaged", "Damaged Goods"),
            ("qc_fail", "QC Inspection Failed"),
            ("unverified", "Unverified / Pending Inspection"),
            ("expired", "Expired / Near Expiry"),
            ("other", "Other"),
        ],
        string="Hold Reason",
        required=True,
        default="unverified",
        tracking=True,
    )
    notes = fields.Text(string="Inspection / Hold Notes")
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("quarantined", "Quarantined"),
            ("released", "Released"),
            ("scrapped", "Scrapped"),
            ("returned", "Returned"),
        ],
        string="Status",
        default="draft",
        required=True,
        tracking=True,
    )
    responsible_id = fields.Many2one("res.users", string="Held By", default=lambda self: self.env.user, readonly=True)
    resolved_by_id = fields.Many2one("res.users", string="Resolved By", readonly=True)
    resolved_date = fields.Datetime(string="Resolved On", readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                seq = self.env["ir.sequence"].next_by_code("zgil.quarantine.record")
                vals["name"] = seq or _("QRN-%s") % fields.Date.today().strftime("%Y%m%d")
        return super().create(vals_list)

    @api.onchange("warehouse_id")
    def _onchange_warehouse_id(self):
        if self.warehouse_id:
            if not self.source_location_id:
                self.source_location_id = self.warehouse_id.lot_stock_id
            if not self.release_location_id:
                self.release_location_id = self.warehouse_id.lot_stock_id
            if not self.quarantine_location_id:
                q_loc = self.env["stock.location"].search([
                    ("warehouse_id", "=", self.warehouse_id.id),
                    ("usage", "=", "internal"),
                    ("zgil_is_quarantine", "=", True),
                ], limit=1)
                self.quarantine_location_id = q_loc

    def _create_internal_move(self, src_loc, dest_loc, origin):
        self.ensure_one()
        move_vals = {
            "product_id": self.product_id.id,
            "product_uom_qty": self.quantity,
            "product_uom": self.product_id.uom_id.id,
            "location_id": src_loc.id,
            "location_dest_id": dest_loc.id,
            "quantity": self.quantity,
            "picked": True,
        }
        picking = self.env["stock.picking"].create({
            "picking_type_id": self.warehouse_id.int_type_id.id,
            "location_id": src_loc.id,
            "location_dest_id": dest_loc.id,
            "origin": origin,
            "move_ids": [Command.create(move_vals)],
        })
        picking.action_confirm()
        if self.lot_id and picking.move_ids.move_line_ids:
            picking.move_ids.move_line_ids[0].lot_id = self.lot_id.id
        return picking

    def action_move_to_quarantine(self):
        for rec in self:
            if rec.state != "draft":
                raise UserError(_("Only draft quarantine holds can be moved to quarantine."))
            if rec.quantity <= 0:
                raise UserError(_("Quantity must be greater than zero."))
            picking = rec._create_internal_move(
                rec.source_location_id,
                rec.quarantine_location_id,
                _("Quarantine Hold %s") % rec.name,
            )
            picking.button_validate()
            rec.write({
                "state": "quarantined",
                "transfer_picking_id": picking.id,
            })

    def action_release(self):
        for rec in self:
            if rec.state != "quarantined":
                raise UserError(_("Only quarantined stock can be released."))
            dest = rec.release_location_id or rec.warehouse_id.lot_stock_id
            picking = rec._create_internal_move(
                rec.quarantine_location_id,
                dest,
                _("Quarantine Release %s") % rec.name,
            )
            picking.button_validate()
            rec.write({
                "state": "released",
                "release_location_id": dest.id,
                "transfer_picking_id": picking.id,
                "resolved_by_id": self.env.user.id,
                "resolved_date": fields.Datetime.now(),
            })

    def action_scrap(self):
        for rec in self:
            if rec.state != "quarantined":
                raise UserError(_("Only quarantined stock can be scrapped."))
            scrap = self.env["stock.scrap"].create({
                "product_id": rec.product_id.id,
                "scrap_qty": rec.quantity,
                "product_uom_id": rec.product_id.uom_id.id,
                "location_id": rec.quarantine_location_id.id,
                "lot_id": rec.lot_id.id if rec.lot_id else False,
                "origin": _("Quarantine Scrap %s") % rec.name,
                "company_id": rec.company_id.id,
            })
            scrap.action_validate()
            rec.write({
                "state": "scrapped",
                "resolved_by_id": self.env.user.id,
                "resolved_date": fields.Datetime.now(),
            })

    def action_mark_returned(self):
        for rec in self:
            if rec.state != "quarantined":
                raise UserError(_("Only quarantined stock can be marked returned."))
            rec.write({
                "state": "returned",
                "resolved_by_id": self.env.user.id,
                "resolved_date": fields.Datetime.now(),
            })
