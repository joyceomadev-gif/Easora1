# -*- coding: utf-8 -*-
from odoo import api, fields, models, _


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
        res = super().action_post()
        for payment in self:
            if payment.zgil_wht_amount > 0 and not payment.zgil_wht_cert_number:
                payment.zgil_wht_cert_number = self.env["ir.sequence"].next_by_code("zgil.wht.certificate")
        return res
