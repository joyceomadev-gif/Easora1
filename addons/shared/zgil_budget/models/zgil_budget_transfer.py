# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class ZgilBudgetTransfer(models.Model):
    _name = "zgil.budget.transfer"
    _description = "Budget Transfer"
    _inherit = ["mail.thread", "tier.validation"]
    _state_from = ["draft"]
    _state_to = ["done"]
    _tier_validation_manual_config = False

    name = fields.Char(string="Reference", required=True, default="New", copy=False)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
    )
    currency_id = fields.Many2one(
        "res.currency",
        related="company_id.currency_id",
        readonly=True,
    )
    source_line_id = fields.Many2one(
        "crossovered.budget.lines",
        string="Source Budget Line",
        required=True,
        domain="[('company_id', '=', company_id)]",
        tracking=True,
    )
    dest_line_id = fields.Many2one(
        "crossovered.budget.lines",
        string="Destination Budget Line",
        required=True,
        domain="[('company_id', '=', company_id)]",
        tracking=True,
    )
    amount = fields.Monetary(string="Transfer Amount", required=True, tracking=True)
    reason = fields.Text(string="Reason")
    state = fields.Selection(
        [("draft", "Draft"), ("done", "Transferred"), ("cancel", "Cancelled")],
        string="Status",
        default="draft",
        readonly=True,
        copy=False,
        tracking=True,
    )

    @api.constrains("amount", "source_line_id", "dest_line_id", "company_id")
    def _check_transfer_rules(self):
        for rec in self:
            if rec.amount <= 0:
                raise ValidationError(_("Transfer amount must be strictly positive."))
            if rec.source_line_id == rec.dest_line_id:
                raise ValidationError(_("Source and destination budget lines must be different."))
            if (
                rec.source_line_id.company_id != rec.company_id
                or rec.dest_line_id.company_id != rec.company_id
            ):
                raise ValidationError(_("Budget transfer lines must belong to the same company."))
            if (
                rec.source_line_id.date_from > rec.dest_line_id.date_to
                or rec.dest_line_id.date_from > rec.source_line_id.date_to
            ):
                raise ValidationError(
                    _("Budget transfer lines must fall within the same fiscal period.")
                )

    def _check_tier_before_transfer(self):
        for rec in self:
            rec.invalidate_recordset(["review_ids", "need_validation", "validation_status"])
            if rec.review_ids:
                if rec.validation_status != "validated":
                    raise ValidationError(
                        _("Budget transfer %s requires tier approval before execution.")
                        % rec.display_name
                    )
            elif rec.need_validation:
                raise ValidationError(
                    _("Budget transfer %s requires tier validation before execution.")
                    % rec.display_name
                )

    def action_transfer(self):
        self._check_tier_before_transfer()
        for rec in self:
            if rec.state != "draft":
                raise ValidationError(_("Only draft budget transfers can be executed."))
            rec._check_transfer_rules()
            if rec.currency_id.compare_amounts(rec.amount, rec.source_line_id.available_amount) > 0:
                raise ValidationError(
                    _("Insufficient available budget on %s (available: %s, requested: %s).")
                    % (rec.source_line_id.display_name, rec.source_line_id.available_amount, rec.amount)
                )

            # Preserve om_account_budget sign convention: negative = cost budget, positive = revenue/unsigned
            src_sign = -1.0 if rec.source_line_id.planned_amount < 0 else 1.0
            dst_sign = -1.0 if rec.dest_line_id.planned_amount < 0 else (
                -1.0 if rec.source_line_id.planned_amount < 0 else 1.0
            )
            rec.source_line_id.planned_amount -= src_sign * rec.amount
            rec.dest_line_id.planned_amount += dst_sign * rec.amount
            rec.state = "done"
        return True

    def action_cancel(self):
        for rec in self:
            if rec.state == "done":
                raise ValidationError(_("Completed budget transfers cannot be cancelled."))
            rec.state = "cancel"
        return True
