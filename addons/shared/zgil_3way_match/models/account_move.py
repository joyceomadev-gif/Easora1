# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.float_utils import float_compare


class AccountMove(models.Model):
    _inherit = "account.move"

    release_to_pay = fields.Selection(
        [
            ("yes", "Yes"),
            ("no", "No"),
            ("exception", "Exception"),
        ],
        string="Release to Pay",
        compute="_compute_release_to_pay",
        store=True,
        copy=False,
        help="Computed 3-way match status on this vendor bill:\n"
             "- Yes: ready to pay.\n"
             "- No: not yet receivable/billable or already paid/fully billed.\n"
             "- Exception: discrepancy or non-PO line requiring review.",
    )
    release_to_pay_manual = fields.Selection(
        [
            ("yes", "Yes"),
            ("no", "No"),
            ("exception", "Exception"),
        ],
        string="Should Be Paid",
        compute="_compute_release_to_pay_manual",
        inverse="_inverse_release_to_pay_manual",
        store=True,
        readonly=False,
        copy=False,
        help="Manually review or override whether this vendor bill should be paid.",
    )
    force_release_to_pay = fields.Boolean(
        string="Force Status",
        copy=False,
        help="Set automatically when 'Should Be Paid' is manually changed. Uncheck to revert to the computed status.",
    )

    @api.depends(
        "move_type",
        "payment_state",
        "force_release_to_pay",
        "release_to_pay_manual",
        "invoice_line_ids.can_be_paid",
        "invoice_line_ids.display_type",
    )
    def _compute_release_to_pay(self):
        for move in self:
            if move.move_type not in ("in_invoice", "in_refund"):
                move.release_to_pay = "no"
                continue
            if move.payment_state == "paid":
                move.release_to_pay = "no"
                continue
            if move.force_release_to_pay and move.release_to_pay_manual:
                move.release_to_pay = move.release_to_pay_manual
                continue
            product_lines = move.invoice_line_ids.filtered(lambda l: l.display_type == "product")
            if not product_lines:
                move.release_to_pay = "no"
                continue
            statuses = set(product_lines.mapped("can_be_paid"))
            if "exception" in statuses or (len(statuses) > 1):
                move.release_to_pay = "exception"
            elif "yes" in statuses:
                move.release_to_pay = "yes"
            else:
                move.release_to_pay = "no"

    @api.depends("release_to_pay", "force_release_to_pay")
    def _compute_release_to_pay_manual(self):
        for move in self:
            if not move.force_release_to_pay:
                move.release_to_pay_manual = move.release_to_pay

    def _inverse_release_to_pay_manual(self):
        for move in self:
            if move.move_type in ("in_invoice", "in_refund") and move.release_to_pay_manual:
                move.force_release_to_pay = True
                move.release_to_pay = move.release_to_pay_manual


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
        copy=False,
    )

    @api.depends(
        "display_type",
        "quantity",
        "price_unit",
        "product_uom_id",
        "currency_id",
        "move_id.move_type",
        "move_id.state",
        "purchase_line_id",
        "purchase_line_id.product_qty",
        "purchase_line_id.qty_received",
        "purchase_line_id.qty_invoiced",
        "purchase_line_id.price_unit",
        "purchase_line_id.product_uom_id",
        "purchase_line_id.order_id.currency_id",
        "product_id.purchase_method",
    )
    def _compute_can_be_paid(self):
        qty_precision = self.env["decimal.precision"].precision_get("Product Unit")
        today = fields.Date.context_today(self)
        for line in self:
            move = line.move_id
            if move.move_type not in ("in_invoice", "in_refund") or line.display_type != "product":
                line.can_be_paid = "no"
                continue
            po_line = line.purchase_line_id
            if not po_line:
                line.can_be_paid = "exception"
                continue

            # Convert bill line quantity into PO line UoM
            line_qty = line.quantity
            if line.product_uom_id and po_line.product_uom_id and line.product_uom_id != po_line.product_uom_id:
                line_qty = line.product_uom_id._compute_quantity(line_qty, po_line.product_uom_id)

            # Sign factor: vendor bills add, refunds subtract
            signed_qty = -line_qty if move.move_type == "in_refund" else line_qty
            # Other non-cancelled bills on this PO line (exclude self if counted in qty_invoiced)
            in_qty_invoiced = move.state != "cancel"
            other_invoiced = po_line.qty_invoiced - (signed_qty if in_qty_invoiced else 0.0)

            ordered = po_line.product_qty
            received = po_line.qty_received
            total_invoiced = po_line.qty_invoiced if in_qty_invoiced else (other_invoiced + signed_qty)
            control_policy = line.product_id.purchase_method or "receive"

            # Check unit price match (converted to PO currency at today's date)
            po_currency = po_line.order_id.currency_id or move.company_id.currency_id
            bill_currency = move.currency_id or move.company_id.currency_id
            bill_price = (
                bill_currency._convert(line.price_unit, po_currency, move.company_id, today)
                if bill_currency != po_currency
                else line.price_unit
            )
            price_mismatch = float_compare(
                bill_price, po_line.price_unit, precision_rounding=po_currency.rounding or 0.01
            ) != 0

            # Other bills already cover the full ordered quantity -> 'no'
            if float_compare(other_invoiced, ordered, precision_digits=qty_precision) >= 0:
                line.can_be_paid = "no"
                continue

            if control_policy == "purchase":
                if float_compare(total_invoiced, ordered, precision_digits=qty_precision) > 0:
                    line.can_be_paid = "exception"
                elif price_mismatch:
                    line.can_be_paid = "exception"
                else:
                    line.can_be_paid = "yes"
            else:
                # Received policy
                if float_compare(received, 0.0, precision_digits=qty_precision) == 0 and float_compare(
                    line_qty, ordered, precision_digits=qty_precision
                ) <= 0:
                    line.can_be_paid = "no"
                elif float_compare(total_invoiced, received, precision_digits=qty_precision) > 0:
                    line.can_be_paid = "exception"
                elif price_mismatch:
                    line.can_be_paid = "exception"
                else:
                    line.can_be_paid = "yes"


class AccountPaymentRegister(models.TransientModel):
    _inherit = "account.payment.register"

    def _create_payments(self):
        """Safety policy: block payment creation for bills not released to pay unless manually overridden."""
        blocked = self.line_ids.move_id.filtered(
            lambda m: m.move_type in ("in_invoice", "in_refund")
            and m.release_to_pay in ("no", "exception")
        )
        if blocked:
            raise ValidationError(
                _(
                    "Payment blocked by 3-way matching on bill(s): %s. "
                    "Review the discrepancy or manually set 'Should Be Paid' to 'Yes' to override."
                )
                % ", ".join(blocked.mapped("display_name"))
            )
        return super()._create_payments()


class AccountPayment(models.Model):
    _inherit = "account.payment"

    def action_post(self):
        """Safety policy: block posting payments linked to bills not released to pay."""
        for payment in self:
            blocked = (payment.reconciled_bill_ids | payment.invoice_ids).filtered(
                lambda m: m.move_type in ("in_invoice", "in_refund")
                and m.release_to_pay in ("no", "exception")
            )
            if blocked:
                raise ValidationError(
                    _(
                        "Payment %s cannot be posted while linked bill(s) %s are not released to pay."
                    )
                    % (payment.display_name, ", ".join(blocked.mapped("display_name")))
                )
        return super().action_post()
