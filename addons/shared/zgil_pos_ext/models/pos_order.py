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
                lines_payload.append({
                    "product_id": line.product_id.id,
                    "qty": line.qty,
                    "lot_names": [l.lot_name for l in line.pack_lot_ids if l.lot_name],
                })
            res = config.zgil_check_online_stock_and_lots(lines_payload)
            if not res.get("ok"):
                raise ValidationError(res.get("reason") or _("POS stock/lot validation failed."))

    def action_pos_order_paid(self):
        self._check_zgil_online_stock_and_lots()
        res = super().action_pos_order_paid()
        AuditLog = self.env["zgil.pos.audit.log"].sudo()
        for order in self:
            if (order.amount_total or 0.0) < 0.0:
                AuditLog.create({
                    "session_id": order.session_id.id,
                    "order_id": order.id,
                    "order_uuid": order.uuid or False,
                    "pos_reference": order.pos_reference or order.name,
                    "cashier_id": order.employee_id.id if order.employee_id else False,
                    "action_type": "refund",
                    "details": _("POS refund finalized (total=%.2f)") % order.amount_total,
                    "company_id": order.company_id.id,
                })
        return res

    def action_pos_order_cancel(self):
        res = super().action_pos_order_cancel()
        AuditLog = self.env["zgil.pos.audit.log"].sudo()
        for order in self:
            AuditLog.create({
                "session_id": order.session_id.id,
                "order_id": order.id,
                "order_uuid": order.uuid or False,
                "pos_reference": order.pos_reference or order.name,
                "cashier_id": order.employee_id.id if order.employee_id else False,
                "action_type": "order_cancel",
                "details": _("POS order cancelled"),
                "company_id": order.company_id.id,
            })
        return res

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
            payload = order.get("data") if isinstance(order.get("data"), dict) else order
            if not self.env.su:
                order.pop("zgil_is_offline_sync", None)
                payload.pop("zgil_is_offline_sync", None)
            disc_pin = order.pop("zgil_discount_approver_pin", None) or payload.pop("zgil_discount_approver_pin", None)
            price_pin = order.pop("zgil_price_approver_pin", None) or payload.pop("zgil_price_approver_pin", None)
            if disc_pin or price_pin:
                disc_pins = dict(self.env.context.get("zgil_discount_pins_by_ref") or {})
                price_pins = dict(self.env.context.get("zgil_price_pins_by_ref") or {})
                for key in (payload.get("uuid"), payload.get("pos_reference"), payload.get("name")):
                    if key:
                        if disc_pin:
                            disc_pins[key] = disc_pin
                        if price_pin:
                            price_pins[key] = price_pin
                return super(
                    PosOrder,
                    self.with_context(zgil_discount_pins_by_ref=disc_pins, zgil_price_pins_by_ref=price_pins),
                )._process_order(order, existing_order)
        return super()._process_order(order, existing_order)

    @api.model
    def sync_from_ui(self, orders):
        disc_pins = dict(self.env.context.get("zgil_discount_pins_by_ref") or {})
        price_pins = dict(self.env.context.get("zgil_price_pins_by_ref") or {})
        for o in (orders or []):
            if not isinstance(o, dict):
                continue
            payload = o.get("data") if isinstance(o.get("data"), dict) else o
            # S8-B2 / F-m2: Strip client-supplied offline flag unconditionally (flat or nested data).
            o.pop("zgil_is_offline_sync", None)
            payload.pop("zgil_is_offline_sync", None)
            disc_pin = o.pop("zgil_discount_approver_pin", None) or payload.pop("zgil_discount_approver_pin", None)
            price_pin = o.pop("zgil_price_approver_pin", None) or payload.pop("zgil_price_approver_pin", None)
            if disc_pin or price_pin:
                for key in (payload.get("uuid"), payload.get("pos_reference"), payload.get("name")):
                    if key:
                        if disc_pin:
                            disc_pins[key] = disc_pin
                        if price_pin:
                            price_pins[key] = price_pin
        ctx_self = self.with_context(
            zgil_offline_pos_sync=False,
            zgil_discount_pins_by_ref=disc_pins,
            zgil_price_pins_by_ref=price_pins,
        )
        try:
            return super(PosOrder, ctx_self).sync_from_ui(orders)
        except Exception as exc:
            SyncLog = self.env["zgil.pos.sync.log"].sudo()
            for o in (orders or []):
                raw = o if isinstance(o, dict) else {}
                data = raw.get("data") if isinstance(raw.get("data"), dict) else raw
                SyncLog.log_sync_event({
                    "name": data.get("pos_reference") or data.get("name") or data.get("uuid") or "POS-SYNC-ERR",
                    "session_id": data.get("session_id") or False,
                    "state": "failed",
                    "error_message": str(exc),
                    "payload_json": json.dumps(raw, default=str)[:4000],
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

    def _resolve_zgil_pricing_approver(self, order, action_type, pin_ctx_key):
        AuditLog = self.env["zgil.pos.audit.log"].sudo()
        is_manager = (
            self.env.su
            or self.env.user.has_group("point_of_sale.group_pos_manager")
            or self.env.user.has_group("base.group_system")
        )
        if is_manager:
            return self.env["hr.employee"].sudo().search([("user_id", "=", self.env.user.id)], limit=1), True

        pins_by_ref = self.env.context.get(pin_ctx_key) or {}
        keys = [k for k in (order.uuid, order.pos_reference, order.name) if k]
        pin = next((pins_by_ref[k] for k in keys if k in pins_by_ref), None)
        if pin:
            approver = AuditLog._verify_manager_pin(pin, session=order.session_id)
            if approver:
                return approver, True

        refs = [r for r in (order.pos_reference, order.name) if r]
        or_parts = [("order_id", "=", order.id)]
        if order.uuid:
            or_parts.append(("order_uuid", "=", order.uuid))
        if refs:
            or_parts.append(("pos_reference", "in", refs))
        match_domain = or_parts[0:1] if len(or_parts) == 1 else (["|"] * (len(or_parts) - 1) + or_parts)
        existing = AuditLog.search(
            [
                ("action_type", "=", action_type),
                ("approver_id", "!=", False),
                ("session_id", "=", order.session_id.id),
            ] + match_domain,
            limit=1,
        )
        if existing:
            return existing.approver_id, True
        return self.env["hr.employee"], False

    def _ensure_zgil_pricing_audit(self, order, approver, action_type, details):
        AuditLog = self.env["zgil.pos.audit.log"].sudo()
        or_parts = [("order_id", "=", order.id)]
        if order.uuid:
            or_parts.append(("order_uuid", "=", order.uuid))
        match_domain = or_parts[0:1] if len(or_parts) == 1 else ["|"] + or_parts
        existing = AuditLog.search(
            [
                ("action_type", "=", action_type),
                ("session_id", "=", order.session_id.id),
            ] + match_domain,
            limit=1,
        )
        if existing:
            if not existing.order_id:
                existing.write({
                    "order_id": order.id,
                    "pos_reference": order.pos_reference or order.name or existing.pos_reference,
                })
            return
        AuditLog.create({
            "session_id": order.session_id.id,
            "order_id": order.id,
            "order_uuid": order.uuid or False,
            "pos_reference": order.pos_reference or order.name,
            "cashier_id": order.employee_id.id if order.employee_id else False,
            "approver_id": approver.id if approver else False,
            "action_type": action_type,
            "details": details,
            "company_id": order.company_id.id,
        })

    def _check_zgil_pricing_controls(self):
        for line in self:
            if line.qty == 0.0 or not line.order_id:
                continue
            order = line.order_id
            config = order.session_id.config_id
            if not config:
                continue

            # 1. POS-18: Cashier discount cap
            disc = line.discount or 0.0
            max_pct = config.zgil_max_cashier_discount_pct
            if disc > 0.0 and max_pct < 100.0 and disc > max_pct:
                approver, ok = self._resolve_zgil_pricing_approver(
                    order, "discount_override", "zgil_discount_pins_by_ref"
                )
                if not ok:
                    raise ValidationError(
                        _(
                            "Discount %.2f%% on '%s' exceeds the cashier limit of %.2f%% "
                            "without Manager PIN approval (POS-18)."
                        )
                        % (disc, line.product_id.display_name, max_pct)
                    )
                self._ensure_zgil_pricing_audit(
                    order,
                    approver,
                    "discount_override",
                    _("Server-verified discount %.2f%% on %s (cap %.2f%%)")
                    % (disc, line.product_id.display_name, max_pct),
                )

            # 2. POS-71 / S8r2-B1 / F-m3: Price override check (sales decrease OR refund price change)
            if line.product_id:
                base_price = line.product_id.lst_price or 0.0
                if order.currency_id and order.company_id.currency_id and order.currency_id != order.company_id.currency_id:
                    base_price = order.company_id.currency_id._convert(
                        base_price, order.currency_id, order.company_id, fields.Date.context_today(order)
                    )
                if order.pricelist_id:
                    pl_price = order.pricelist_id._get_product_price(
                        line.product_id, abs(line.qty), uom=line.product_uom_id
                    )
                    if pl_price > 0.0:
                        base_price = min(base_price, pl_price) if base_price > 0.0 else pl_price
                unit_p = line.price_unit or 0.0
                is_violation = (
                    (line.qty > 0.0 and base_price > 0.0 and unit_p < base_price - 0.01)
                    or (line.qty < 0.0 and base_price > 0.0 and abs(unit_p - base_price) > 0.01)
                )
                if is_violation:
                    approver, ok = self._resolve_zgil_pricing_approver(
                        order, "price_override", "zgil_price_pins_by_ref"
                    )
                    if not ok:
                        raise ValidationError(
                            _(
                                "Price override on '%s' (%.2f < %.2f) requires Manager PIN approval (POS-71)."
                            )
                            % (line.product_id.display_name, line.price_unit or 0.0, base_price)
                        )
                    self._ensure_zgil_pricing_audit(
                        order,
                        approver,
                        "price_override",
                        _("Server-verified price override %.2f -> %.2f on %s")
                        % (base_price, line.price_unit or 0.0, line.product_id.display_name),
                    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("analytic_distribution") and vals.get("order_id"):
                order = self.env["pos.order"].browse(vals["order_id"])
                if order.session_id.config_id.analytic_distribution:
                    vals["analytic_distribution"] = dict(order.session_id.config_id.analytic_distribution)
        lines = super().create(vals_list)
        lines._check_zgil_pricing_controls()
        return lines

    def write(self, vals):
        res = super().write(vals)
        if "discount" in vals or "price_unit" in vals or "qty" in vals:
            self._check_zgil_pricing_controls()
        return res

    def _prepare_invoice_line(self, **optional_values):
        res = super()._prepare_invoice_line(**optional_values)
        dist = self.analytic_distribution or self.order_id.session_id.config_id.analytic_distribution
        if dist and not res.get("analytic_distribution"):
            res["analytic_distribution"] = dict(dist)
        return res
