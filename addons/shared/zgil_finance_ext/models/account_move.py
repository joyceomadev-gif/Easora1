# -*- coding: utf-8 -*-
from odoo import api, fields, models, _


class AccountMove(models.Model):
    _inherit = "account.move"

    zgil_wht_cert_number = fields.Char(
        string="WHT Certificate No.",
        copy=False,
        readonly=True,
    )
    zgil_wht_gross_amount = fields.Monetary(
        string="WHT Gross Amount",
        compute="_compute_zgil_wht_summary",
    )
    zgil_wht_rate = fields.Float(
        string="WHT Rate (%)",
        compute="_compute_zgil_wht_summary",
    )
    zgil_wht_amount = fields.Monetary(
        string="WHT Deducted",
        compute="_compute_zgil_wht_summary",
    )

    @api.depends("line_ids.tax_line_id", "line_ids.balance", "amount_untaxed")
    def _compute_zgil_wht_summary(self):
        for move in self:
            wht_lines = move.line_ids.filtered(
                lambda l: l.tax_line_id
                and (l.tax_line_id.amount < 0 or "wht" in (l.tax_line_id.name or "").lower())
            )
            wht_amt = sum(abs(l.balance) for l in wht_lines)
            move.zgil_wht_amount = wht_amt
            move.zgil_wht_gross_amount = abs(move.amount_untaxed) if wht_amt > 0 else 0.0
            if wht_lines:
                move.zgil_wht_rate = max(abs(t.amount) for t in wht_lines.mapped("tax_line_id"))
            else:
                move.zgil_wht_rate = 0.0

    def action_generate_wht_certificate(self):
        self.ensure_one()
        if not self.zgil_wht_cert_number:
            self.zgil_wht_cert_number = self.env["ir.sequence"].next_by_code(
                "zgil.wht.certificate"
            ) or _("WHT-NEW")
        return self.env.ref("zgil_finance_ext.action_report_zgil_wht_certificate").report_action(self)

    def action_post(self):
        res = super().action_post()
        for move in self:
            if move.move_type == "in_invoice" and move.zgil_wht_amount > 0 and not move.zgil_wht_cert_number:
                move.zgil_wht_cert_number = self.env["ir.sequence"].next_by_code("zgil.wht.certificate")
        return res
