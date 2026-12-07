# -*- coding: utf-8 -*-
import logging

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)

BUDGET_OVERRUN_POLICIES = [
    ("none", "No Check"),
    ("warn", "Warn Only"),
    ("approval", "Require Approval to Exceed"),
    ("block", "Hard Block"),
]


class CrossoveredBudget(models.Model):
    _name = "crossovered.budget"
    _inherit = ["crossovered.budget", "tier.validation"]
    _state_from = ["draft"]
    _state_to = ["confirm", "validate"]
    _tier_validation_manual_config = False

    budget_type = fields.Selection(
        [("opex", "OPEX"), ("capex", "CAPEX")],
        string="Budget Type",
        default="opex",
        required=True,
        tracking=True,
    )
    analytic_account_id = fields.Many2one(
        "account.analytic.account",
        string="Project / Analytic Account",
        tracking=True,
        help="Optional analytic or project link for this budget.",
    )
    overrun_policy = fields.Selection(
        BUDGET_OVERRUN_POLICIES,
        string="Overrun Policy",
        default="warn",
        required=True,
        tracking=True,
    )
    zgil_version = fields.Integer(
        string="Budget Version",
        default=1,
        copy=False,
        tracking=True,
    )
    zgil_parent_budget_id = fields.Many2one(
        "crossovered.budget",
        string="Previous Version",
        copy=False,
    )

    def action_create_new_version(self):
        """BUD-06: Clone budget & lines into a new draft revision with incremented zgil_version."""
        self.ensure_one()
        new_version = (self.zgil_version or 1) + 1
        base_name = (self.name or "Budget").split(" (v")[0]
        new_budget = self.copy({
            "name": f"{base_name} (v{new_version})",
            "state": "draft",
            "zgil_version": new_version,
            "zgil_parent_budget_id": self.id,
        })
        return new_budget

    def _check_budget_tier_validation(self):
        for budget in self:
            if budget.state not in self._state_from:
                continue
            budget.invalidate_recordset(["review_ids", "need_validation", "validation_status"])
            if budget.review_ids:
                if budget.validation_status != "validated":
                    raise ValidationError(
                        _("Budget %s requires tier approval before confirmation or validation.")
                        % budget.display_name
                    )
            elif budget.need_validation:
                raise ValidationError(
                    _("Budget %s requires tier validation before confirmation or validation.")
                    % budget.display_name
                )

    def action_budget_confirm(self):
        self._check_budget_tier_validation()
        return super().action_budget_confirm()

    def action_budget_validate(self):
        self._check_budget_tier_validation()
        return super().action_budget_validate()


class CrossoveredBudgetLines(models.Model):
    _inherit = "crossovered.budget.lines"

    budget_type = fields.Selection(
        related="crossovered_budget_id.budget_type",
        string="Budget Type",
        store=True,
        readonly=True,
    )
    overrun_policy = fields.Selection(
        BUDGET_OVERRUN_POLICIES,
        string="Overrun Policy",
        compute="_compute_overrun_policy",
        store=True,
        readonly=False,
    )
    precommitted_amount = fields.Monetary(
        string="Precommitted Amount",
        compute="_compute_commitments_and_available",
        help="Approved purchase requisitions not yet converted to confirmed POs.",
    )
    committed_amount = fields.Monetary(
        string="Committed Amount",
        compute="_compute_commitments_and_available",
        help="Confirmed purchase orders minus posted vendor bill amounts.",
    )
    available_amount = fields.Monetary(
        string="Available Budget",
        compute="_compute_commitments_and_available",
        help="Planned budget minus precommitted, committed, and actual practical spend.",
    )

    @api.depends("crossovered_budget_id.overrun_policy")
    def _compute_overrun_policy(self):
        for line in self:
            if not line.overrun_policy:
                line.overrun_policy = line.crossovered_budget_id.overrun_policy or "warn"

    def _analytic_share_ratio(self, analytic_distribution):
        """Return the fraction (0.0..1.0) of analytic_distribution matching this line."""
        self.ensure_one()
        if not self.analytic_account_id:
            return 1.0
        if not analytic_distribution:
            return 0.0
        target_id = str(self.analytic_account_id.id)
        percent = sum(
            float(share)
            for key, share in analytic_distribution.items()
            if target_id in str(key).split(",")
        )
        return max(0.0, percent / 100.0)

    def _product_expense_account(self, product):
        if not product:
            return self.env["account.account"]
        return product.property_account_expense_id or product.categ_id.property_account_expense_categ_id

    def _matches_budget_post(self, account):
        self.ensure_one()
        if not self.general_budget_id:
            return True
        if not account:
            return False
        return account in self.general_budget_id.account_ids

    def _convert_to_line_currency(self, amount, src_currency, date):
        self.ensure_one()
        if not src_currency or src_currency == self.currency_id:
            return amount
        return src_currency._convert(amount, self.currency_id, self.company_id, date or fields.Date.today())

    def _pr_line_unconverted_amount(self, pr_line):
        """Compute unconverted precommitted amount for one purchase.request.line (Conflict C11)."""
        self.ensure_one()
        if not pr_line.estimated_cost or pr_line.product_qty <= 0:
            return 0.0
        pr_date = pr_line.date_required or (pr_line.request_id.date_start if pr_line.request_id else False)
        if not pr_date or not (self.date_from <= pr_date <= self.date_to):
            return 0.0
        account = self._product_expense_account(pr_line.product_id)
        if not self._matches_budget_post(account):
            return 0.0
        ratio = self._analytic_share_ratio(pr_line.analytic_distribution)
        if ratio <= 0.0:
            return 0.0

        confirmed_po_lines = pr_line.purchase_lines.filtered(
            lambda pol: pol.state in ("purchase", "done")
        )
        converted_qty = sum(confirmed_po_lines.mapped("product_qty"))
        remaining_ratio = max(0.0, (pr_line.product_qty - converted_qty) / pr_line.product_qty)
        if remaining_ratio <= 0.0:
            return 0.0

        base_amt = pr_line.estimated_cost * remaining_ratio * ratio
        return self._convert_to_line_currency(base_amt, pr_line.currency_id, pr_date)

    def _po_line_unbilled_amount(self, po_line):
        """Compute unbilled committed amount for one purchase.order.line (Conflict C11)."""
        self.ensure_one()
        if po_line.display_type or po_line.state not in ("purchase", "done"):
            return 0.0
        po_date = (
            po_line.order_id.date_order.date()
            if po_line.order_id.date_order
            else (po_line.date_planned.date() if po_line.date_planned else False)
        )
        if not po_date or not (self.date_from <= po_date <= self.date_to):
            return 0.0
        account = self._product_expense_account(po_line.product_id)
        if not self._matches_budget_post(account):
            return 0.0
        ratio = self._analytic_share_ratio(po_line.analytic_distribution)
        if ratio <= 0.0:
            return 0.0

        po_amt = self._convert_to_line_currency(
            po_line.price_subtotal, po_line.currency_id, po_date
        )
        posted_inv_lines = po_line.invoice_lines.filtered(
            lambda invl: invl.move_id.state == "posted"
            and invl.move_id.move_type in ("in_invoice", "in_refund")
        )
        billed_amt = 0.0
        for invl in posted_inv_lines:
            sign = 1.0 if invl.move_id.move_type == "in_invoice" else -1.0
            billed_amt += sign * abs(invl.balance)

        unbilled = max(0.0, po_amt - billed_amt)
        return unbilled * ratio

    def _compute_commitments_and_available(self):
        PurchaseRequestLine = self.env["purchase.request.line"].sudo()
        PurchaseOrderLine = self.env["purchase.order.line"].sudo()

        for line in self:
            if not (line.date_from and line.date_to and line.company_id):
                line.precommitted_amount = 0.0
                line.committed_amount = 0.0
                line.available_amount = abs(line.planned_amount)
                continue

            pr_lines = PurchaseRequestLine.search([
                ("company_id", "=", line.company_id.id),
                ("request_state", "=", "approved"),
            ])
            precommitted = sum(line._pr_line_unconverted_amount(prl) for prl in pr_lines)

            po_lines = PurchaseOrderLine.search([
                ("company_id", "=", line.company_id.id),
                ("state", "in", ("purchase", "done")),
                ("display_type", "=", False),
            ])
            committed = sum(line._po_line_unbilled_amount(pol) for pol in po_lines)

            currency = line.currency_id
            line.precommitted_amount = currency.round(precommitted)
            line.committed_amount = currency.round(committed)
            line.available_amount = currency.round(
                abs(line.planned_amount)
                - line.precommitted_amount
                - line.committed_amount
                - abs(line.practical_amount)
            )

    def _get_committed_amount(self):
        self.ensure_one()
        return self.precommitted_amount + self.committed_amount

    @api.model
    def _enforce_zgil_overrun_policy(self, company, items, record):
        """Check `items` against confirmed/validated budget lines and apply overrun_policy."""
        items = [item for item in items if item.get("amount")]
        if not items:
            return
        dates = [item["date"] for item in items if item.get("date")]
        if not dates:
            return
        budget_lines = self.sudo().search([
            ("company_id", "=", company.id),
            ("crossovered_budget_state", "in", ("confirm", "validate")),
            ("date_from", "<=", max(dates)),
            ("date_to", ">=", min(dates)),
        ])
        overrun_msgs = []
        must_block = False
        needs_approval = False

        for line in budget_lines:
            currency = line.currency_id
            new_amt = 0.0
            for item in items:
                if not (line.date_from <= item["date"] <= line.date_to):
                    continue
                if not line._matches_budget_post(item.get("account")):
                    continue
                ratio = line._analytic_share_ratio(item.get("analytic_distribution"))
                if ratio <= 0.0:
                    continue
                net_item_amt = max(0.0, item["amount"] - item.get("already_precommitted", 0.0))
                new_amt += net_item_amt * ratio

            new_amt = currency.round(new_amt)
            if currency.compare_amounts(new_amt, 0.0) <= 0:
                continue

            if currency.compare_amounts(new_amt, line.available_amount) > 0:
                policy = line.overrun_policy or line.crossovered_budget_id.overrun_policy or "warn"
                if policy == "none":
                    continue
                excess = currency.round(new_amt - line.available_amount)
                msg = _(
                    "%(line)s: available %(avail)s, requested %(req)s (exceeds by %(excess)s)"
                ) % {
                    "line": line.display_name,
                    "avail": line.available_amount,
                    "req": new_amt,
                    "excess": excess,
                }
                overrun_msgs.append(msg)
                if policy == "block":
                    must_block = True
                elif policy == "approval" and not record.zgil_budget_overrun_approved:
                    needs_approval = True

        if not overrun_msgs:
            return

        joined = "\n".join(overrun_msgs)
        if must_block:
            raise ValidationError(
                _("Budget overrun blocked for %s:\n%s") % (record.display_name, joined)
            )
        if needs_approval:
            raise ValidationError(
                _("Budget overrun requires manager approval for %s:\n%s") % (record.display_name, joined)
            )
        _logger.warning("Budget overrun warning on %s: %s", record.display_name, joined)
        if hasattr(record, "message_post"):
            record.message_post(
                body=_("Budget Overrun Warning:\n%s") % joined,
            )
