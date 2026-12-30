# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class ZgilBatchPayment(models.Model):
    _name = "zgil.batch.payment"
    _description = "Easorar Batch Payment"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date desc, id desc"

    name = fields.Char(
        string="Reference",
        required=True,
        copy=False,
        default=lambda self: _("New"),
    )
    batch_type = fields.Selection(
        [
            ("inbound", "Inbound (Customer Payments)"),
            ("outbound", "Outbound (Vendor Payments)"),
        ],
        string="Batch Type",
        required=True,
        default="inbound",
        tracking=True,
    )
    journal_id = fields.Many2one(
        "account.journal",
        string="Bank Journal",
        required=True,
        domain="[('type', '=', 'bank')]",
        default=lambda self: self.env["account.journal"].search(
            [("type", "=", "bank"), ("company_id", "=", self.env.company.id)], limit=1
        ),
        tracking=True,
    )
    payment_method_id = fields.Many2one(
        "account.payment.method",
        string="Payment Method",
        domain="[('payment_type', '=', batch_type)]",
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
        related="journal_id.company_id",
        store=True,
        readonly=True,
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
        compute="_compute_state",
        store=True,
        tracking=True,
    )

    @api.depends("journal_id", "journal_id.currency_id", "company_id.currency_id")
    def _compute_currency_id(self):
        for batch in self:
            batch.currency_id = batch.journal_id.currency_id or batch.company_id.currency_id

    def _get_active_payments(self):
        self.ensure_one()
        return self.payment_ids.filtered(lambda p: p.state not in ("canceled", "rejected"))

    @api.depends("payment_ids", "payment_ids.amount", "payment_ids.currency_id", "payment_ids.state", "currency_id")
    def _compute_totals(self):
        for batch in self:
            active_payments = batch._get_active_payments()
            batch.payment_count = len(active_payments)
            total = 0.0
            for pay in active_payments:
                if batch.currency_id and pay.currency_id and pay.currency_id != batch.currency_id:
                    total += pay.currency_id._convert(
                        pay.amount,
                        batch.currency_id,
                        batch.company_id or self.env.company,
                        pay.date or batch.date or fields.Date.context_today(batch),
                    )
                else:
                    total += pay.amount
            batch.amount_total = total

    @api.depends("payment_ids", "payment_ids.state", "payment_ids.is_sent", "payment_ids.is_matched")
    def _compute_state(self):
        for batch in self:
            active_payments = batch._get_active_payments()
            if not active_payments:
                batch.state = "draft"
            elif all(p.is_sent and p.is_matched for p in active_payments):
                batch.state = "reconciled"
            elif all(p.is_sent for p in active_payments):
                batch.state = "sent"
            else:
                batch.state = "draft"

    @api.constrains("payment_ids", "journal_id", "batch_type", "payment_method_id")
    def _check_payments(self):
        for batch in self:
            for pay in batch._get_active_payments():
                if pay.journal_id != batch.journal_id:
                    raise ValidationError(
                        _("Payment %s uses journal %s, expected %s.")
                        % (pay.display_name, pay.journal_id.display_name, batch.journal_id.display_name)
                    )
                if pay.payment_type != batch.batch_type:
                    raise ValidationError(
                        _("Payment %s has type '%s', expected '%s'.")
                        % (pay.display_name, pay.payment_type, batch.batch_type)
                    )
                if batch.payment_method_id and pay.payment_method_id != batch.payment_method_id:
                    raise ValidationError(
                        _("Payment %s uses payment method %s, expected %s.")
                        % (pay.display_name, pay.payment_method_id.display_name, batch.payment_method_id.display_name)
                    )
                if pay.currency_id.is_zero(pay.amount):
                    raise ValidationError(
                        _("Zero-amount payment %s cannot be included in a batch.") % pay.display_name
                    )

    def _check_payments_not_in_other_batch(self, payment_commands, current_batch=None):
        """Prevent silently moving a payment from another batch via create/write."""
        target_ids = []
        for cmd in payment_commands or []:
            if not isinstance(cmd, (list, tuple)) or not cmd:
                continue
            if cmd[0] == 4 and len(cmd) >= 2:
                target_ids.append(cmd[1])
            elif cmd[0] == 6 and len(cmd) >= 3:
                target_ids.extend(cmd[2])
        if not target_ids:
            return
        payments = self.env["account.payment"].browse(target_ids)
        conflicts = payments.filtered(
            lambda p: p.zgil_batch_payment_id and p.zgil_batch_payment_id != current_batch
        )
        if conflicts:
            raise ValidationError(
                _("Payment(s) already belong to another batch: %s.")
                % ", ".join(conflicts.mapped("display_name"))
            )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("payment_ids"):
                self._check_payments_not_in_other_batch(vals["payment_ids"])
            if not vals.get("name") or vals.get("name") == _("New"):
                batch_type = vals.get("batch_type") or "inbound"
                seq_code = (
                    "zgil.batch.payment.inbound"
                    if batch_type == "inbound"
                    else "zgil.batch.payment.outbound"
                )
                vals["name"] = (
                    self.env["ir.sequence"].next_by_code(seq_code)
                    or _("New")
                )
        return super().create(vals_list)

    def write(self, vals):
        if vals.get("payment_ids"):
            for batch in self:
                self._check_payments_not_in_other_batch(vals["payment_ids"], current_batch=batch)
        res = super().write(vals)
        if "batch_type" in vals and "name" not in vals:
            for batch in self:
                seq_code = (
                    "zgil.batch.payment.inbound"
                    if batch.batch_type == "inbound"
                    else "zgil.batch.payment.outbound"
                )
                batch.name = self.env["ir.sequence"].next_by_code(seq_code) or batch.name
        return res

    def action_validate(self):
        for batch in self:
            if batch.state != "draft":
                raise UserError(_("Only draft batches can be validated."))
            active_payments = batch._get_active_payments()
            if not active_payments:
                raise UserError(_("Add at least one active payment before validating the batch."))
            invalid_state = active_payments.filtered(lambda p: p.state not in ("in_process", "paid"))
            if invalid_state:
                raise UserError(
                    _("All payments in a batch must be confirmed (In Process or Paid) before validation.")
                )
            already_sent = active_payments.filtered("is_sent")
            if already_sent:
                raise UserError(
                    _("Payment(s) already marked as sent: %s.")
                    % ", ".join(already_sent.mapped("display_name"))
                )
            active_payments.mark_as_sent()

    def action_reset_draft(self):
        for batch in self:
            if batch.state != "sent":
                raise UserError(_("Only sent batches can be reset to draft."))
            batch._get_active_payments().unmark_as_sent()


class AccountPaymentBatch(models.Model):
    _inherit = "account.payment"

    zgil_batch_payment_id = fields.Many2one(
        "zgil.batch.payment",
        string="Batch Payment",
        ondelete="set null",
        copy=False,
    )

    def action_open_zgil_batch_payment(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Batch Payment"),
            "res_model": "zgil.batch.payment",
            "res_id": self.zgil_batch_payment_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_create_zgil_batch_payment(self):
        if not self:
            raise UserError(_("Select at least one payment to create a batch."))
        journals = self.mapped("journal_id")
        if len(journals) != 1 or journals.type != "bank":
            raise UserError(_("All selected payments must belong to the same bank journal."))
        payment_types = set(self.mapped("payment_type"))
        if len(payment_types) != 1:
            raise UserError(_("All selected payments must have the same payment type (inbound or outbound)."))
        invalid_state = self.filtered(lambda p: p.state not in ("in_process", "paid"))
        if invalid_state:
            raise UserError(_("Only In Process or Paid payments can be added to a batch."))
        already_sent = self.filtered("is_sent")
        if already_sent:
            raise UserError(_("One or more selected payments are already marked as sent."))
        already_batched = self.filtered("zgil_batch_payment_id")
        if already_batched:
            raise UserError(_("One or more selected payments are already in a batch."))

        batch = self.env["zgil.batch.payment"].create({
            "batch_type": next(iter(payment_types)),
            "journal_id": journals.id,
            "payment_method_id": self[:1].payment_method_id.id,
            "payment_ids": [(6, 0, self.ids)],
        })
        return {
            "type": "ir.actions.act_window",
            "name": _("Batch Payment"),
            "res_model": "zgil.batch.payment",
            "res_id": batch.id,
            "view_mode": "form",
            "target": "current",
        }
