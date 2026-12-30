# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError


class AccountMove(models.Model):
    _inherit = "account.move"

    zgil_match_status = fields.Selection(
        [
            ("na", "Not Applicable"),
            ("ok", "Matched"),
            ("mismatch", "Mismatch"),
        ],
        string="3-Way Match Status",
        compute="_compute_zgil_three_way_match",
        store=True,
    )
    zgil_payment_hold = fields.Boolean(
        string="Payment Hold",
        default=False,
        copy=False,
        tracking=True,
        help="Blocks vendor payment registration/posting until released by an Accounting Manager.",
    )
    zgil_match_override_user_id = fields.Many2one(
        "res.users",
        string="Hold Released By",
        readonly=True,
        copy=False,
    )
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

    @api.depends(
        "move_type",
        "state",
        "company_id.zgil_three_way_match_mode",
        "company_id.zgil_match_qty_tolerance_pct",
        "company_id.zgil_match_price_tolerance_pct",
        "invoice_line_ids.product_id",
        "invoice_line_ids.quantity",
        "invoice_line_ids.price_unit",
        "invoice_line_ids.purchase_line_id",
        "invoice_line_ids.purchase_line_id.qty_received",
        "invoice_line_ids.purchase_line_id.price_unit",
    )
    def _compute_zgil_three_way_match(self):
        for move in self:
            if move.move_type not in ("in_invoice", "in_refund"):
                move.zgil_match_status = "na"
                continue
            if move.company_id.zgil_three_way_match_mode == "none":
                move.zgil_match_status = "na"
                continue

            stockable_po_lines = move.invoice_line_ids.filtered(
                lambda l: l.display_type == "product"
                and l.product_id.is_storable
                and l.purchase_line_id
            )
            if not stockable_po_lines:
                # Services or non-PO lines remain 2-way
                move.zgil_match_status = "na"
                continue

            mismatch = False
            qty_tol_pct = move.company_id.zgil_match_qty_tolerance_pct or 0.0
            price_tol_pct = move.company_id.zgil_match_price_tolerance_pct or 0.0

            for line in stockable_po_lines:
                po_line = line.purchase_line_id
                qty_received = po_line.qty_received or 0.0
                # po_line.qty_invoiced already includes all non-cancelled (draft + posted) bills
                effective_invoiced = po_line.qty_invoiced or 0.0
                qty_tol = qty_received * (qty_tol_pct / 100.0)
                if effective_invoiced > qty_received + qty_tol + 1e-6:
                    mismatch = True
                    break

                if po_line.price_unit > 0 and line.price_unit > 0:
                    po_currency = po_line.order_id.currency_id or move.company_id.currency_id
                    bill_currency = move.currency_id or move.company_id.currency_id
                    bill_price_in_po_currency = (
                        bill_currency._convert(
                            line.price_unit,
                            po_currency,
                            move.company_id,
                            move.invoice_date or move.date or fields.Date.context_today(move),
                        )
                        if bill_currency != po_currency
                        else line.price_unit
                    )
                    price_diff_pct = abs(bill_price_in_po_currency - po_line.price_unit) / po_line.price_unit * 100.0
                    if price_diff_pct > price_tol_pct + 1e-6:
                        mismatch = True
                        break

            move.zgil_match_status = "mismatch" if mismatch else "ok"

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
        for move in self:
            if move.move_type not in ("in_invoice", "in_refund"):
                continue
            mode = move.company_id.zgil_three_way_match_mode
            if mode == "none":
                continue
            if move.zgil_match_status == "mismatch":
                if mode == "block_post":
                    raise ValidationError(
                        _(
                            "3-Way Match Mismatch on %s: billed quantity or price exceeds received/PO tolerance. "
                            "Posting is blocked by company 3-way matching policy."
                        )
                        % move.display_name
                    )
                if mode == "payment_hold" and not move.zgil_match_override_user_id:
                    move.zgil_payment_hold = True
        res = super().action_post()
        for move in self:
            if move.move_type == "in_invoice" and move.zgil_wht_amount > 0 and not move.zgil_wht_cert_number:
                move.zgil_wht_cert_number = self.env["ir.sequence"].next_by_code("zgil.wht.certificate")
        return res

    def action_release_payment_hold(self):
        if not (
            self.env.user.has_group("account.group_account_manager")
            or self.env.user.has_group("base.group_system")
        ):
            raise AccessError(_("Only an Accounting Manager can release a 3-way match payment hold."))
        self.write({
            "zgil_payment_hold": False,
            "zgil_match_override_user_id": self.env.user.id,
        })
        return True
