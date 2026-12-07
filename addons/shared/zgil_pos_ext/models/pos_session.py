# -*- coding: utf-8 -*-
from odoo import fields, models, _
from odoo.exceptions import AccessError, ValidationError


class PosSession(models.Model):
    _inherit = "pos.session"

    analytic_distribution = fields.Json(
        related="config_id.analytic_distribution",
        string="Branch Analytic Distribution",
        readonly=True,
    )
    zgil_variance_reason = fields.Text(
        string="Cash Variance Reason",
        help="Required explanation when closing cash difference exceeds the configured tolerance.",
    )
    zgil_supervisor_variance_limit = fields.Float(
        related="config_id.zgil_supervisor_variance_limit",
        string="Supervisor Variance Limit",
        readonly=True,
    )
    zgil_variance_approved_by = fields.Many2one(
        "res.users",
        string="Variance Approved By",
        readonly=True,
        copy=False,
    )
    zgil_variance_approved_at = fields.Datetime(
        string="Variance Approved At",
        readonly=True,
        copy=False,
    )

    def write(self, vals):
        if "zgil_variance_approved_by" in vals and not self.env.su:
            if not (
                self.env.user.has_group("point_of_sale.group_pos_manager")
                or self.env.user.has_group("base.group_system")
            ):
                raise AccessError(_("Only a POS Manager can approve cash variances (POS-34)."))
        return super().write(vals)

    def action_approve_cash_variance(self):
        if not (
            self.env.su
            or self.env.user.has_group("point_of_sale.group_pos_manager")
            or self.env.user.has_group("base.group_system")
        ):
            raise AccessError(_("Only a POS Manager can approve cash variances above the supervisor limit (POS-34)."))
        self.sudo().write({
            "zgil_variance_approved_by": self.env.user.id,
            "zgil_variance_approved_at": fields.Datetime.now(),
        })
        AuditLog = self.env["zgil.pos.audit.log"].sudo()
        approver_emp = self.env["hr.employee"].sudo().search([("user_id", "=", self.env.user.id)], limit=1)
        for session in self:
            AuditLog.create({
                "session_id": session.id,
                "approver_id": approver_emp.id if approver_emp else False,
                "action_type": "cash_variance",
                "details": _("Cash variance approved (diff=%.2f, reason=%s)")
                % (session.cash_register_difference or 0.0, session.zgil_variance_reason or ""),
                "company_id": session.company_id.id,
            })
        return True

    def _check_zgil_cash_variance(self):
        for session in self:
            if not session.config_id.cash_control:
                continue
            diff = abs(session.cash_register_difference or 0.0)
            tolerance = session.config_id.zgil_variance_tolerance or 0.0
            if diff > tolerance and not (session.zgil_variance_reason or "").strip():
                raise ValidationError(
                    _(
                        "Cash variance of %.2f exceeds the allowed tolerance of %.2f for %s. "
                        "Please provide a Cash Variance Reason before closing."
                    )
                    % (diff, tolerance, session.name)
                )
            sup_limit = session.config_id.zgil_supervisor_variance_limit or 0.0
            if sup_limit > 0.0 and diff > sup_limit and not session.zgil_variance_approved_by:
                raise ValidationError(
                    _(
                        "Cash variance of %.2f exceeds the supervisor approval limit of %.2f for %s. "
                        "A POS Manager must approve the variance before closing (POS-34)."
                    )
                    % (diff, sup_limit, session.name)
                )

    def set_zgil_variance_reason(self, reason):
        self.ensure_one()
        self.write({"zgil_variance_reason": (reason or "").strip()})
        return True

    def close_session_from_ui(self, bank_payment_method_diff_pairs=None):
        self._check_zgil_cash_variance()
        return super().close_session_from_ui(bank_payment_method_diff_pairs=bank_payment_method_diff_pairs)

    def action_pos_session_closing_control(self, balancing_account=False, amount_to_balance=0, bank_payment_method_diffs=None):
        self._check_zgil_cash_variance()
        return super().action_pos_session_closing_control(
            balancing_account=balancing_account,
            amount_to_balance=amount_to_balance,
            bank_payment_method_diffs=bank_payment_method_diffs,
        )

    def _get_sale_vals(self, key, sale_vals):
        partial_vals = super()._get_sale_vals(key, sale_vals)
        if self.config_id.analytic_distribution and not partial_vals.get("analytic_distribution"):
            partial_vals["analytic_distribution"] = dict(self.config_id.analytic_distribution)
        return partial_vals
