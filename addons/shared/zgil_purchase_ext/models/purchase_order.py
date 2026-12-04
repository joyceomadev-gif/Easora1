# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    zgil_revision = fields.Integer(
        string="Revision",
        default=0,
        copy=False,
        tracking=True,
    )
    zgil_cancel_reason = fields.Text(
        string="Cancellation Reason",
        copy=False,
        tracking=True,
    )

    def action_create_revision(self):
        for order in self:
            if order.state not in ("purchase", "done"):
                raise ValidationError(_("Only confirmed or locked Purchase Orders can be revised."))
            new_rev = order.zgil_revision + 1
            if "review_ids" in order._fields and order.review_ids:
                summary = ", ".join(
                    f"{r.name} ({r.status} by {r.done_by.name or 'N/A'})"
                    for r in order.review_ids
                )
                order.message_post(
                    body=_("Superseded tier approval evidence for Revision #%s: %s")
                    % (order.zgil_revision, summary)
                )
                order.sudo().review_ids.unlink()
            order.write({
                "state": "draft",
                "zgil_revision": new_rev,
            })
            order.message_post(
                body=_("Purchase Order unlocked for Revision #%s.") % new_rev,
            )
        return True

    def button_cancel(self):
        for order in self:
            if order.picking_ids.filtered(lambda p: p.state == "done"):
                raise ValidationError(
                    _("Cannot cancel %s: completed receipts already exist (PRC-10).") % order.display_name
                )
            if order.invoice_ids.filtered(lambda m: m.state == "posted"):
                raise ValidationError(
                    _("Cannot cancel %s: posted vendor bills already exist (PRC-10).") % order.display_name
                )
            if not order.zgil_cancel_reason:
                raise ValidationError(
                    _("Please provide a Cancellation Reason before cancelling %s (PRC-10).")
                    % order.display_name
                )
        return super().button_cancel()

    def _create_picking(self):
        # Purchase officers may confirm POs without direct warehouse operator access (INV-05).
        return super(PurchaseOrder, self.sudo())._create_picking()


class PurchaseOrderLine(models.Model):
    _inherit = "purchase.order.line"

    zgil_qty_outstanding = fields.Float(
        string="Outstanding Qty",
        compute="_compute_zgil_qty_outstanding",
        store=True,
    )
    zgil_delivery_schedule_note = fields.Char(
        string="Delivery Schedule / Split Note",
        help="Optional split delivery schedule note (PRC-15).",
    )

    @api.depends("product_qty", "qty_received", "order_id.state", "display_type")
    def _compute_zgil_qty_outstanding(self):
        for line in self:
            if line.display_type or line.order_id.state not in ("purchase", "done"):
                line.zgil_qty_outstanding = 0.0
            else:
                line.zgil_qty_outstanding = max(0.0, (line.product_qty or 0.0) - (line.qty_received or 0.0))

    @api.model_create_multi
    def create(self, vals_list):
        order_ids = [
            v["order_id"]
            for v in vals_list
            if v.get("order_id") and not v.get("display_type")
        ]
        if order_ids:
            locked_orders = self.env["purchase.order"].browse(order_ids).filtered(
                lambda o: o.state in ("purchase", "done")
            )
            if locked_orders:
                raise ValidationError(
                    _(
                        "Cannot add lines to confirmed Purchase Order %s directly. "
                        "Use 'Create Revision' first (PRC-09)."
                    )
                    % ", ".join(locked_orders.mapped("display_name"))
                )
        return super().create(vals_list)

    def write(self, vals):
        if "product_qty" in vals or "price_unit" in vals:
            locked = self.filtered(
                lambda l: not l.display_type and l.order_id.state in ("purchase", "done")
            )
            if locked:
                raise ValidationError(
                    _(
                        "Cannot modify quantity or unit price on confirmed Purchase Order %s directly. "
                        "Use 'Create Revision' first (PRC-09)."
                    )
                    % ", ".join(locked.mapped("order_id.display_name"))
                )
        return super().write(vals)
