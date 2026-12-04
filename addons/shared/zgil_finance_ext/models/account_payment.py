# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class AccountPaymentRegister(models.TransientModel):
    _inherit = "account.payment.register"

    def _create_payments(self):
        held_bills = self.line_ids.move_id.filtered(lambda m: m.zgil_payment_hold)
        if held_bills:
            raise ValidationError(
                _(
                    "Payment blocked by 3-way matching hold on bill(s): %s. "
                    "An Accounting Manager must release the payment hold first."
                )
                % ", ".join(held_bills.mapped("display_name"))
            )
        return super()._create_payments()


class AccountPayment(models.Model):
    _inherit = "account.payment"

    zgil_purchase_id = fields.Many2one(
        "purchase.order",
        string="Linked Purchase Order",
        domain="[('partner_id', '=', partner_id), ('company_id', '=', company_id)]",
        copy=False,
        help="Optional Purchase Order linked to this supplier advance/prepayment (AP-12).",
    )
    zgil_wht_cert_number = fields.Char(
        string="WHT Certificate No.",
        copy=False,
        readonly=True,
    )
    zgil_wht_rate = fields.Float(
        string="WHT Rate (%)",
        default=0.0,
    )
    zgil_wht_gross_amount = fields.Monetary(
        string="WHT Gross Amount",
        compute="_compute_zgil_wht_amounts",
    )
    zgil_wht_amount = fields.Monetary(
        string="WHT Deducted",
        compute="_compute_zgil_wht_amounts",
    )

    @api.depends("amount", "zgil_wht_rate", "reconciled_bill_ids.zgil_wht_amount", "reconciled_bill_ids.zgil_wht_gross_amount")
    def _compute_zgil_wht_amounts(self):
        for payment in self:
            bills = payment.reconciled_bill_ids.filtered(lambda b: b.zgil_wht_amount > 0)
            if bills:
                payment.zgil_wht_gross_amount = sum(bills.mapped("zgil_wht_gross_amount"))
                payment.zgil_wht_amount = sum(bills.mapped("zgil_wht_amount"))
            elif payment.zgil_wht_rate > 0 and payment.amount > 0:
                payment.zgil_wht_gross_amount = payment.amount
                payment.zgil_wht_amount = payment.currency_id.round(
                    payment.amount * (payment.zgil_wht_rate / 100.0)
                )
            else:
                payment.zgil_wht_gross_amount = 0.0
                payment.zgil_wht_amount = 0.0

    def action_generate_wht_certificate(self):
        self.ensure_one()
        if not self.zgil_wht_cert_number:
            self.zgil_wht_cert_number = self.env["ir.sequence"].next_by_code(
                "zgil.wht.certificate"
            ) or _("WHT-NEW")
        return self.env.ref("zgil_finance_ext.action_report_zgil_wht_certificate_payment").report_action(self)

    def action_post(self):
        for payment in self:
            held = (payment.reconciled_bill_ids | payment.invoice_ids).filtered(
                lambda m: m.zgil_payment_hold
            )
            if not held and payment.zgil_purchase_id:
                held = payment.zgil_purchase_id.invoice_ids.filtered(
                    lambda m: m.zgil_payment_hold
                )
            if (
                not held
                and not (payment.reconciled_bill_ids or payment.invoice_ids or payment.zgil_purchase_id)
                and payment.payment_type == "outbound"
                and payment.partner_type == "supplier"
                and payment.partner_id
            ):
                held = self.env["account.move"].search([
                    ("partner_id", "=", payment.partner_id.id),
                    ("company_id", "=", payment.company_id.id),
                    ("move_type", "in", ("in_invoice", "in_refund")),
                    ("zgil_payment_hold", "=", True),
                    ("state", "=", "posted"),
                    ("amount_residual", ">", 0.0),
                ])
            if held:
                raise ValidationError(
                    _(
                        "Payment %s cannot be posted while linked bill(s) %s are on 3-way match payment hold."
                    )
                    % (payment.display_name, ", ".join(held.mapped("display_name")))
                )
        res = super().action_post()
        for payment in self:
            if payment.zgil_wht_amount > 0 and not payment.zgil_wht_cert_number:
                payment.zgil_wht_cert_number = self.env["ir.sequence"].next_by_code("zgil.wht.certificate")
        return res


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    def reconcile(self):
        held = self.mapped("move_id").filtered(lambda m: m.zgil_payment_hold)
        if held:
            raise ValidationError(
                _(
                    "Cannot reconcile payment against bill(s) %s while on 3-way match payment hold."
                )
                % ", ".join(held.mapped("display_name"))
            )
        return super().reconcile()
