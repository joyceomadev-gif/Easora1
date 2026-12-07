# -*- coding: utf-8 -*-
import hashlib

from odoo import api, fields, models, _
from odoo.exceptions import AccessError


class ZgilPosAuditLog(models.Model):
    _name = "zgil.pos.audit.log"
    _description = "POS Exception & Override Audit Log"
    _order = "create_date desc, id desc"

    session_id = fields.Many2one("pos.session", string="POS Session", index=True, ondelete="set null")
    config_id = fields.Many2one(related="session_id.config_id", string="POS Config", store=True, index=True)
    order_id = fields.Many2one("pos.order", string="POS Order", index=True, ondelete="set null")
    order_uuid = fields.Char(string="Order UUID", index=True)
    pos_reference = fields.Char(string="Receipt Reference", index=True)
    cashier_id = fields.Many2one("hr.employee", string="Cashier")
    user_id = fields.Many2one("res.users", string="System User", default=lambda self: self.env.user, readonly=True)
    approver_id = fields.Many2one("hr.employee", string="Approving Manager")
    action_type = fields.Selection(
        [
            ("reprint", "Receipt Reprint"),
            ("price_override", "Price Override"),
            ("discount_override", "Discount Override"),
            ("refund", "POS Refund"),
            ("order_cancel", "Order Cancellation"),
            ("cash_variance", "Cash Variance"),
        ],
        string="Action Type",
        required=True,
        index=True,
    )
    details = fields.Text(string="Details")
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=lambda self: self.env.company,
        index=True,
    )

    @api.model
    def _verify_manager_pin(self, pin, session=None):
        """RR-M3: Verify manager PIN strictly within session's POS managers / company POS managers."""
        if not pin:
            return self.env["hr.employee"]
        pin_str = str(pin).strip()
        pin_sha1 = hashlib.sha1(pin_str.encode()).hexdigest()
        if session and session.config_id and session.config_id.advanced_employee_ids:
            candidates = session.config_id.advanced_employee_ids.sudo().filtered(
                lambda e: e.pin in (pin_str, pin_sha1)
            )
            if candidates:
                return candidates[:1]
        company = session.company_id if session and session.company_id else self.env.company
        pos_mgr_group = self.env.ref("point_of_sale.group_pos_manager", raise_if_not_found=False)
        if not pos_mgr_group:
            return self.env["hr.employee"]
        return self.env["hr.employee"].sudo().search([
            ("company_id", "=", company.id),
            ("pin", "in", [pin_str, pin_sha1]),
            ("user_id.group_ids", "in", pos_mgr_group.id),
        ], limit=1)

    @api.model
    def log_pos_exception(self, vals):
        """RR-M2/RR-M3: Require verified Manager PIN or POS Manager role for all exception/override logs."""
        vals = vals or {}
        allowed = {
            "session_id",
            "order_id",
            "order_uuid",
            "pos_reference",
            "cashier_id",
            "action_type",
            "details",
        }
        clean_vals = {k: v for k, v in vals.items() if k in allowed and v is not False}
        session = self.env["pos.session"]
        if clean_vals.get("session_id"):
            session = self.env["pos.session"].sudo().browse(clean_vals["session_id"])
            if session.exists():
                if not self.env.su and session.company_id.id not in self.env.user.company_ids.ids:
                    raise AccessError(_("Cannot log POS audit entry for a session in another company."))
                clean_vals["company_id"] = session.company_id.id

        is_manager = (
            self.env.su
            or self.env.user.has_group("point_of_sale.group_pos_manager")
            or self.env.user.has_group("base.group_system")
        )

        approver_pin = vals.get("approver_pin")
        if approver_pin:
            approver = self._verify_manager_pin(approver_pin, session=session)
            if not approver:
                raise AccessError(_("Invalid Manager PIN for POS exception."))
            clean_vals["approver_id"] = approver.id
        elif not is_manager:
            raise AccessError(
                _("POS exception/override '%s' requires a verified Manager PIN.")
                % clean_vals.get("action_type", "")
            )
        elif vals.get("approver_id"):
            clean_vals["approver_id"] = vals["approver_id"]

        rec = self.sudo().create(clean_vals)
        return rec.id
