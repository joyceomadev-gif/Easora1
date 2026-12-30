# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.tools.float_utils import float_compare


class AccountMove(models.Model):
    _inherit = "account.move"

    release_to_pay = fields.Selection(
        [
            ("yes", "Yes"),
            ("no", "No"),
            ("exception", "Exception"),
        ],
        string="Should Be Paid",
        compute="_compute_release_to_pay",
        inverse="_inverse_release_to_pay",
        store=True,
        readonly=False,
        help="Indicates whether this vendor bill is matched with its purchase order and receipts:\n"
             "- Yes: all lines match within tolerance and bill can be paid.\n"
             "- No: billed qty exceeds expected qty (ordered or received based on control policy).\n"
             "- Exception: unit price or quantity discrepancy requires review.",
    )
    release_to_pay_manual = fields.Selection(
        [
            ("yes", "Yes"),
            ("no", "No"),
            ("exception", "Exception"),
        ],
        string="Should Be Paid (Manual)",
        copy=False,
        readonly=True,
    )
    force_release_to_pay = fields.Boolean(
        string="Force Status",
        copy=False,
        help="Manually overrides the computed Release to Pay status on this bill.",
    )

    @api.depends(
        "move_type",
        "force_release_to_pay",
        "release_to_pay_manual",
        "invoice_line_ids.can_be_paid",
        "invoice_line_ids.display_type",
    )
    def _compute_release_to_pay(self):
        for move in self:
            if move.move_type not in ("in_invoice", "in_refund"):
                move.release_to_pay = False
                continue
            if move.force_release_to_pay and move.release_to_pay_manual:
                move.release_to_pay = move.release_to_pay_manual
                continue
            product_lines = move.invoice_line_ids.filtered(lambda l: l.display_type == "product")
            if not product_lines:
                move.release_to_pay = "yes"
                continue
            statuses = set(product_lines.mapped("can_be_paid"))
            if "no" in statuses:
                move.release_to_pay = "no"
            elif "exception" in statuses:
                move.release_to_pay = "exception"
            else:
                move.release_to_pay = "yes"

    def _inverse_release_to_pay(self):
        for move in self:
            if move.move_type in ("in_invoice", "in_refund") and move.release_to_pay:
                move.release_to_pay_manual = move.release_to_pay
                move.force_release_to_pay = True


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    can_be_paid = fields.Selection(
        [
            ("yes", "Yes"),
            ("no", "No"),
            ("exception", "Exception"),
        ],
        string="Can Be Paid",
        compute="_compute_can_be_paid",
        store=True,
    )

    @api.depends(
        "display_type",
        "quantity",
        "price_unit",
        "currency_id",
        "move_id.move_type",
        "move_id.invoice_date",
        "move_id.date",
        "purchase_line_id",
        "purchase_line_id.product_qty",
        "purchase_line_id.qty_received",
        "purchase_line_id.qty_invoiced",
        "purchase_line_id.price_unit",
        "purchase_line_id.order_id.currency_id",
        "product_id.purchase_method",
    )
    def _compute_can_be_paid(self):
        for line in self:
            move = line.move_id
            if move.move_type not in ("in_invoice", "in_refund") or line.display_type != "product":
                line.can_be_paid = "yes"
                continue
            po_line = line.purchase_line_id
            if not po_line:
                # Non-PO bill lines remain payable with exception notice only if policy requires
                line.can_be_paid = "yes"
                continue

            precision = line.product_uom_id.rounding or 0.01
            # Respect purchase control policy: ordered ('purchase') vs received ('receive')
            # Covers both storable products AND services/consumables.
            control_policy = line.product_id.purchase_method or "receive"
            expected_qty = po_line.product_qty if control_policy == "purchase" else po_line.qty_received

            # Compare invoiced quantity against expected quantity
            if float_compare(po_line.qty_invoiced, expected_qty, precision_rounding=precision) > 0:
                line.can_be_paid = "no"
                continue

            # Convert bill unit price into PO currency before comparing
            po_currency = po_line.order_id.currency_id or move.company_id.currency_id
            bill_currency = move.currency_id or move.company_id.currency_id
            bill_date = move.invoice_date or move.date or fields.Date.context_today(line)
            bill_price = (
                bill_currency._convert(line.price_unit, po_currency, move.company_id, bill_date)
                if bill_currency != po_currency
                else line.price_unit
            )
            price_prec = po_currency.rounding or 0.01
            if float_compare(bill_price, po_line.price_unit, precision_rounding=price_prec) != 0:
                line.can_be_paid = "exception"
                continue

            line.can_be_paid = "yes"
