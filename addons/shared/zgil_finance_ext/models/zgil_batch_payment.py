# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class ZgilBatchPayment(models.Model):
    _name = "zgil.batch.payment"
    _description = "Easorar Batch Payment"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date desc, id desc"

    name = fields.Char(
        string="Reference",
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _("New"),
    )
    batch_type = fields.Selection(
        [
            ("inbound", "Inbound (Customer Payments)"),
            ("outbound", "Outbound (Vendor Payments)"),
        ],
        string="Batch Type",
        required=True,
        default="outbound",
        tracking=True,
    )
    journal_id = fields.Many2one(
        "account.journal",
        string="Bank/Cash Journal",
        required=True,
        domain="[('type', 'in', ('bank', 'cash'))]",
        tracking=True,
    )
    date = fields.Date(
        string="Batch Date",
        required=True,
        default=fields.Date.context_today,
        tracking=True,
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
    )
    currency_id = fields.Many2one(
        "res.currency",
        string="Currency",
        compute="_compute_currency_id",
        store=True,
        readonly=True,
    )
    payment_ids = fields.One2many(
        "account.payment",
        "zgil_batch_payment_id",
        string="Payments",
    )
    payment_count = fields.Integer(
        string="Payment Count",
        compute="_compute_totals",
        store=True,
    )
    amount_total = fields.Monetary(
        string="Total Amount",
        currency_field="currency_id",
        compute="_compute_totals",
        store=True,
    )
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("sent", "Sent"),
            ("reconciled", "Reconciled"),
        ],
        string="Status",
        default="draft",
        required=True,
        tracking=True,
    )

    @api.depends("journal_id", "journal_id.currency_id", "company_id.currency_id")
    def _compute_currency_id(self):
        for batch in self:
            batch.currency_id = batch.journal_id.currency_id or batch.company_id.currency_id

    @api.depends("payment_ids", "payment_ids.amount")
    def _compute_totals(self):
        for batch in self:
            batch.payment_count = len(batch.payment_ids)
            batch.amount_total = sum(batch.payment_ids.mapped("amount"))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("name") or vals.get("name") == _("New"):
                vals["name"] = self.env["ir.sequence"].next_by_code("zgil.batch.payment") or _("New")
        return super().create(vals_list)

    def action_validate(self):
        for batch in self:
            if batch.state != "draft":
                raise UserError(_("Only draft batches can be validated."))
            if not batch.payment_ids:
                raise UserError(_("Add at least one payment before validating the batch."))
            wrong_journal = batch.payment_ids.filtered(lambda p: p.journal_id != batch.journal_id)
            if wrong_journal:
                raise UserError(
                    _("All payments in batch %s must use journal %s.")
                    % (batch.name, batch.journal_id.display_name)
                )
            wrong_type = batch.payment_ids.filtered(lambda p: p.payment_type != batch.batch_type)
            if wrong_type:
                raise UserError(
                    _("All payments in batch %s must match batch type '%s'.")
                    % (batch.name, batch.batch_type)
                )
            unposted = batch.payment_ids.filtered(lambda p: p.state != "posted")
            if unposted:
                raise UserError(_("All payments in a batch must be posted before validation."))
            batch.state = "sent"

    def action_reconcile(self):
        for batch in self:
            if batch.state != "sent":
                raise UserError(_("Only sent batches can be marked as reconciled."))
            batch.state = "reconciled"

    def action_reset_draft(self):
        for batch in self:
            if batch.state != "sent":
                raise UserError(_("Only sent batches can be reset to draft."))
            batch.state = "draft"


class AccountPaymentBatch(models.Model):
    _inherit = "account.payment"

    zgil_batch_payment_id = fields.Many2one(
        "zgil.batch.payment",
        string="Batch Payment",
        ondelete="set null",
        copy=False,
    )
