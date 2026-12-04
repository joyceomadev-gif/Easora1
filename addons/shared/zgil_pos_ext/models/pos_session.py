# -*- coding: utf-8 -*-
from odoo import fields, models, _
from odoo.exceptions import ValidationError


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
