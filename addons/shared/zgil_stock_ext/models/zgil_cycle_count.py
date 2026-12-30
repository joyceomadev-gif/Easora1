# -*- coding: utf-8 -*-
from odoo import Command, api, fields, models, _
from odoo.exceptions import UserError


class ZgilCycleCount(models.Model):
    _name = "zgil.cycle.count"
    _description = "Cycle Count Campaign"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "scheduled_date desc, id desc"

    name = fields.Char(string="Reference", required=True, copy=False, readonly=True, default=lambda self: _("New"))
    company_id = fields.Many2one("res.company", string="Company", required=True, default=lambda self: self.env.company)
    warehouse_id = fields.Many2one("stock.warehouse", string="Warehouse", required=True, tracking=True)
    location_id = fields.Many2one(
        "stock.location",
        string="Location (Optional)",
        domain="[('usage', '=', 'internal')]",
    )
    categ_id = fields.Many2one("product.category", string="Product Category (Optional)")
    abc_class = fields.Selection(
        [("all", "All Classes"), ("A", "Class A"), ("B", "Class B"), ("C", "Class C")],
        string="ABC Class Filter",
        default="all",
        help="Requires ABC Inventory Analysis (zgil_reporting) to be calculated on products.",
    )
    scheduled_date = fields.Date(string="Scheduled Date", required=True, default=fields.Date.today, tracking=True)
    assigned_user_id = fields.Many2one("res.users", string="Assigned Counter", tracking=True)
    blind_count = fields.Boolean(
        string="Blind Count",
        default=False,
        help="When enabled, theoretical system quantity is hidden while counting.",
    )
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("in_progress", "In Progress"),
            ("submitted", "Submitted"),
            ("done", "Applied"),
            ("cancel", "Cancelled"),
        ],
        string="Status",
        default="draft",
        required=True,
        tracking=True,
    )
    line_ids = fields.One2many("zgil.cycle.count.line", "cycle_count_id", string="Count Lines")
    variance_line_count = fields.Integer(string="Lines with Variance", compute="_compute_variance_line_count")
    notes = fields.Text(string="Notes")

    @api.depends("line_ids.diff_qty")
    def _compute_variance_line_count(self):
        for rec in self:
            rec.variance_line_count = sum(1 for l in rec.line_ids if abs(l.diff_qty) > 1e-6)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                seq = self.env["ir.sequence"].next_by_code("zgil.cycle.count")
                vals["name"] = seq or _("CC-%s") % fields.Date.today().strftime("%Y%m%d")
        return super().create(vals_list)

    def action_generate_lines(self):
        for rec in self:
            if rec.state != "draft":
                raise UserError(_("Lines can only be generated in Draft state."))
            domain = [
                ("company_id", "=", rec.company_id.id),
                ("location_id.usage", "=", "internal"),
                ("location_id.warehouse_id", "=", rec.warehouse_id.id),
                ("product_id.is_storable", "=", True),
            ]
            if rec.location_id:
                domain.append(("location_id", "child_of", rec.location_id.id))
            if rec.categ_id:
                domain.append(("product_id.categ_id", "child_of", rec.categ_id.id))
            if rec.abc_class and rec.abc_class != "all":
                if "zgil_abc_class" in self.env["product.template"]._fields:
                    domain.append(("product_id.product_tmpl_id.zgil_abc_class", "=", rec.abc_class))
                else:
                    raise UserError(_("ABC Class filter requires zgil_reporting to be installed."))

            quants = self.env["stock.quant"].search(domain)
            rec.line_ids.unlink()
            vals_list = [
                {
                    "cycle_count_id": rec.id,
                    "quant_id": q.id,
                    "product_id": q.product_id.id,
                    "location_id": q.location_id.id,
                    "lot_id": q.lot_id.id if q.lot_id else False,
                    "theoretical_qty": q.quantity,
                    "counted_qty": 0.0 if rec.blind_count else q.quantity,
                    "is_counted": False,
                }
                for q in quants
            ]
            if vals_list:
                self.env["zgil.cycle.count.line"].create(vals_list)

    def action_start(self):
        for rec in self:
            if not rec.line_ids:
                rec.action_generate_lines()
            if not rec.line_ids:
                raise UserError(_("No internal stock quants found matching the cycle count filters."))
            rec.state = "in_progress"

    def action_submit(self):
        for rec in self:
            if rec.state != "in_progress":
                raise UserError(_("Only in-progress cycle counts can be submitted."))
            rec.state = "submitted"

    def action_apply_adjustments(self):
        for rec in self:
            if rec.state != "submitted":
                raise UserError(_("Cycle count must be submitted before applying adjustments."))
            quants_to_apply = self.env["stock.quant"]
            for line in rec.line_ids:
                if line.is_counted or abs(line.diff_qty) > 1e-6:
                    quant = line.quant_id
                    if quant.exists():
                        quant.inventory_quantity = line.counted_qty
                        quants_to_apply |= quant
            if quants_to_apply:
                quants_to_apply.action_apply_inventory()
            rec.state = "done"

    def action_cancel(self):
        self.write({"state": "cancel"})


class ZgilCycleCountLine(models.Model):
    _name = "zgil.cycle.count.line"
    _description = "Cycle Count Line"
    _order = "location_id, product_id, id"

    cycle_count_id = fields.Many2one("zgil.cycle.count", required=True, ondelete="cascade", index=True)
    quant_id = fields.Many2one("stock.quant", string="Stock Quant", required=True, readonly=True)
    product_id = fields.Many2one("product.product", string="Product", required=True, readonly=True)
    product_uom_id = fields.Many2one(related="product_id.uom_id", string="UoM")
    location_id = fields.Many2one("stock.location", string="Location", required=True, readonly=True)
    lot_id = fields.Many2one("stock.lot", string="Lot/Serial", readonly=True)
    theoretical_qty = fields.Float(string="System Qty", digits="Product Unit of Measure", readonly=True)
    counted_qty = fields.Float(string="Counted Qty", digits="Product Unit of Measure")
    diff_qty = fields.Float(string="Variance", digits="Product Unit of Measure", compute="_compute_diff_qty", store=True)
    is_counted = fields.Boolean(string="Counted", default=False)
    notes = fields.Char(string="Note")

    @api.depends("counted_qty", "theoretical_qty")
    def _compute_diff_qty(self):
        for line in self:
            line.diff_qty = (line.counted_qty or 0.0) - (line.theoretical_qty or 0.0)

    @api.onchange("counted_qty")
    def _onchange_counted_qty(self):
        self.is_counted = True
