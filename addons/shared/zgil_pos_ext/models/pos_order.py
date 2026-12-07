# -*- coding: utf-8 -*-
import json

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class PosOrder(models.Model):
    _inherit = "pos.order"

    zgil_is_offline_sync = fields.Boolean(
        string="Offline Synced Order",
        default=False,
        copy=False,
    )

    def _check_zgil_online_stock_and_lots(self):
        for order in self:
            if order.zgil_is_offline_sync or self.env.context.get("zgil_offline_pos_sync"):
                continue
            config = order.session_id.config_id
            if not config or (not config.zgil_block_negative_stock and not config.zgil_block_expired_lots):
                continue
            lines_payload = []
            for line in order.lines:
                if line.qty <= 0:
                    continue
                if line.pack_lot_ids:
                    for lot_line in line.pack_lot_ids:
                        lines_payload.append({
                            "product_id": line.product_id.id,
                            "qty": line.qty,
                            "lot_name": lot_line.lot_name,
                        })
                else:
                    lines_payload.append({
                        "product_id": line.product_id.id,
                        "qty": line.qty,
                    })
            res = config.zgil_check_online_stock_and_lots(lines_payload)
            if not res.get("ok"):
                raise ValidationError(res.get("reason") or _("POS stock/lot validation failed."))

    def action_pos_order_paid(self):
        self._check_zgil_online_stock_and_lots()
        return super().action_pos_order_paid()

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            for vals in vals_list:
                vals.pop("zgil_is_offline_sync", None)
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su and "zgil_is_offline_sync" in vals:
            vals = {k: v for k, v in vals.items() if k != "zgil_is_offline_sync"}
        return super().write(vals)

    @api.model
    def _process_order(self, order, existing_order):
        if isinstance(order, dict):
            if not self.env.su:
                order.pop("zgil_is_offline_sync", None)
            pin = order.pop("zgil_discount_approver_pin", None)
            if pin:
                pins = dict(self.env.context.get("zgil_discount_pins_by_ref") or {})
                for key in (order.get("uuid"), order.get("pos_reference"), order.get("name")):
                    if key:
                        pins[key] = pin
                return super(PosOrder, self.with_context(zgil_discount_pins_by_ref=pins))._process_order(order, existing_order)
        return super()._process_order(order, existing_order)

    @api.model
    def sync_from_ui(self, orders):
        pins = dict(self.env.context.get("zgil_discount_pins_by_ref") or {})
        for o in (orders or []):
            if not isinstance(o, dict):
                continue
            # S8-B2: Strip client-supplied offline flag unconditionally at the RPC boundary.
            o.pop("zgil_is_offline_sync", None)
            if isinstance(o.get("data"), dict):
                o["data"].pop("zgil_is_offline_sync", None)
            pin = o.pop("zgil_discount_approver_pin", None)
            if pin:
                for key in (o.get("uuid"), o.get("pos_reference"), o.get("name")):
                    if key:
                        pins[key] = pin
        ctx_self = self.with_context(zgil_offline_pos_sync=False, zgil_discount_pins_by_ref=pins)
        try:
            return super(PosOrder, ctx_self).sync_from_ui(orders)
        except Exception as exc:
            SyncLog = self.env["zgil.pos.sync.log"].sudo()
            for o in (orders or []):
                data = o if isinstance(o, dict) else {}
                SyncLog.log_sync_event({
                    "name": data.get("pos_reference") or data.get("name") or data.get("uuid") or "POS-SYNC-ERR",
                    "session_id": data.get("session_id") or False,
                    "state": "failed",
                    "error_message": str(exc),
                    "payload_json": json.dumps(data, default=str)[:4000],
                })
            raise

    def unlink(self):
        for order in self:
            if order.state != "draft":
                raise UserError(
                    _("Paid or finalized POS order '%s' cannot be deleted (PRL-05).") % (order.pos_reference or order.name)
                )
            if not self.env.user.has_group("point_of_sale.group_pos_manager"):
                raise UserError(_("Cashiers are not permitted to delete POS orders (PRL-05)."))
        return super().unlink()


class PosOrderLine(models.Model):
    _inherit = "pos.order.line"

    analytic_distribution = fields.Json(
        string="Analytic Distribution",
        help="Branch analytic distribution inherited from the POS config.",
    )
    analytic_precision = fields.Integer(
        store=False,
        default=lambda self: self.env["decimal.precision"].precision_get("Percentage Analytic"),
    )

    def _check_zgil_discount_cap(self):
        AuditLog = self.env["zgil.pos.audit.log"].sudo()
        pins_by_ref = self.env.context.get("zgil_discount_pins_by_ref") or {}
        is_manager = (
            self.env.su
            or self.env.user.has_group("point_of_sale.group_pos_manager")
            or self.env.user.has_group("base.group_system")
        )
        for line in self:
            disc = line.discount or 0.0
            if disc <= 0.0 or line.qty <= 0.0 or not line.order_id:
                continue
            order = line.order_id
            config = order.session_id.config_id
            if not config:
                continue
            max_pct = config.zgil_max_cashier_discount_pct
            if max_pct >= 100.0 or disc <= max_pct:
                continue

            approver = self.env["hr.employee"]
            if is_manager:
                approver = self.env["hr.employee"].sudo().search([("user_id", "=", self.env.user.id)], limit=1)
            else:
                pin = next(
                    (pins_by_ref[k] for k in (order.uuid, order.pos_reference, order.name) if k in pins_by_ref),
                    None,
                )
                if pin:
                    approver = AuditLog._verify_manager_pin(pin, session=order.session_id)
                if not approver:
                    refs = [r for r in (order.pos_reference, order.name) if r]
                    existing = AuditLog.search([
                        ("action_type", "=", "discount_override"),
                        ("approver_id", "!=", False),
                        ("session_id", "=", order.session_id.id),
                        "|",
                        ("order_id", "=", order.id),
                        ("pos_reference", "in", refs or [""]),
                    ], limit=1)
                    if existing:
                        approver = existing.approver_id
                if not approver:
                    raise ValidationError(
                        _(
                            "Discount %.2f%% on '%s' exceeds the cashier limit of %.2f%% "
                            "without Manager PIN approval (POS-18)."
                        )
                        % (disc, line.product_id.display_name, max_pct)
                    )

            already_logged = AuditLog.search_count([
                ("action_type", "=", "discount_override"),
                ("order_id", "=", order.id),
            ])
            if not already_logged:
                AuditLog.create({
                    "session_id": order.session_id.id,
                    "order_id": order.id,
                    "pos_reference": order.pos_reference or order.name,
                    "cashier_id": order.employee_id.id if order.employee_id else False,
                    "approver_id": approver.id if approver else False,
                    "action_type": "discount_override",
                    "details": _("Server-verified discount %.2f%% on %s (cap %.2f%%)")
                    % (disc, line.product_id.display_name, max_pct),
                    "company_id": order.company_id.id,
                })

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("analytic_distribution") and vals.get("order_id"):
                order = self.env["pos.order"].browse(vals["order_id"])
                if order.session_id.config_id.analytic_distribution:
                    vals["analytic_distribution"] = dict(order.session_id.config_id.analytic_distribution)
        lines = super().create(vals_list)
        lines._check_zgil_discount_cap()
        return lines

    def write(self, vals):
        res = super().write(vals)
        if "discount" in vals or "qty" in vals:
            self._check_zgil_discount_cap()
        return res

    def _prepare_invoice_line(self, **optional_values):
        res = super()._prepare_invoice_line(**optional_values)
        dist = self.analytic_distribution or self.order_id.session_id.config_id.analytic_distribution
        if dist and not res.get("analytic_distribution"):
            res["analytic_distribution"] = dict(dist)
        return res
