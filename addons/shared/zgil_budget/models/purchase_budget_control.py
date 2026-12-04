# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import AccessError


class PurchaseRequest(models.Model):
    _inherit = "purchase.request"

    zgil_budget_overrun_approved = fields.Boolean(
        string="Budget Overrun Approved",
        copy=False,
        readonly=True,
        tracking=True,
    )

    def _can_approve_budget_overrun(self):
        return (
            self.env.su
            or self.env.user.has_group("zgil_approval.group_approval_manager")
            or self.env.user.has_group("account.group_account_manager")
            or self.env.user.has_group("base.group_system")
        )

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and not self._can_approve_budget_overrun():
            if self.env.context.get("default_zgil_budget_overrun_approved") or any(
                vals.get("zgil_budget_overrun_approved") for vals in vals_list
            ):
                raise AccessError(
                    _("Only an Approval Manager or Accounting Manager can approve budget overruns.")
                )
        records = super().create(vals_list)
        if not self.env.su and not self._can_approve_budget_overrun():
            if any(records.mapped("zgil_budget_overrun_approved")):
                raise AccessError(
                    _("Only an Approval Manager or Accounting Manager can approve budget overruns.")
                )
        return records

    def write(self, vals):
        if "zgil_budget_overrun_approved" in vals and not self.env.su:
            if not self._can_approve_budget_overrun():
                raise AccessError(_("Only an Approval Manager or Accounting Manager can approve budget overruns."))
        return super().write(vals)

    def action_approve_budget_overrun(self):
        if not self._can_approve_budget_overrun():
            raise AccessError(_("Only an Approval Manager or Accounting Manager can approve budget overruns."))
        self.sudo().write({"zgil_budget_overrun_approved": True})
        return True

    def button_approved(self):
        BudgetLine = self.env["crossovered.budget.lines"].sudo()
        for req in self:
            if req.state not in self._state_from:
                continue
            items = []
            for line in req.line_ids:
                req_date = line.date_required or req.date_start or fields.Date.context_today(req)
                account = BudgetLine._product_expense_account(line.product_id)
                amt = line.estimated_cost
                if line.currency_id and line.currency_id != req.company_id.currency_id:
                    amt = line.currency_id._convert(amt, req.company_id.currency_id, req.company_id, req_date)
                items.append({
                    "date": req_date,
                    "account": account,
                    "analytic_distribution": line.analytic_distribution,
                    "amount": amt,
                })
            BudgetLine._enforce_zgil_overrun_policy(req.company_id, items, req)
        return super().button_approved()


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    zgil_budget_overrun_approved = fields.Boolean(
        string="Budget Overrun Approved",
        copy=False,
        readonly=True,
        tracking=True,
    )

    def _can_approve_budget_overrun(self):
        return (
            self.env.su
            or self.env.user.has_group("zgil_approval.group_approval_manager")
            or self.env.user.has_group("account.group_account_manager")
            or self.env.user.has_group("base.group_system")
        )

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and not self._can_approve_budget_overrun():
            if self.env.context.get("default_zgil_budget_overrun_approved") or any(
                vals.get("zgil_budget_overrun_approved") for vals in vals_list
            ):
                raise AccessError(
                    _("Only an Approval Manager or Accounting Manager can approve budget overruns.")
                )
        records = super().create(vals_list)
        if not self.env.su and not self._can_approve_budget_overrun():
            if any(records.mapped("zgil_budget_overrun_approved")):
                raise AccessError(
                    _("Only an Approval Manager or Accounting Manager can approve budget overruns.")
                )
        return records

    def write(self, vals):
        if "zgil_budget_overrun_approved" in vals and not self.env.su:
            if not self._can_approve_budget_overrun():
                raise AccessError(_("Only an Approval Manager or Accounting Manager can approve budget overruns."))
        return super().write(vals)

    def action_approve_budget_overrun(self):
        if not self._can_approve_budget_overrun():
            raise AccessError(_("Only an Approval Manager or Accounting Manager can approve budget overruns."))
        self.sudo().write({"zgil_budget_overrun_approved": True})
        return True

    def button_confirm(self):
        BudgetLine = self.env["crossovered.budget.lines"].sudo()
        for order in self:
            if order.state not in ("draft", "sent"):
                continue
            po_date = (
                order.date_order.date()
                if order.date_order
                else fields.Date.context_today(order)
            )
            items = []
            for line in order.order_line:
                if line.display_type:
                    continue
                account = BudgetLine._product_expense_account(line.product_id)
                amt = line.price_subtotal
                if line.currency_id and line.currency_id != order.company_id.currency_id:
                    amt = line.currency_id._convert(amt, order.company_id.currency_id, order.company_id, po_date)
                # Exclude spend already precommitted by linked approved purchase request lines
                already_precommitted = 0.0
                for pr_line in line.purchase_request_lines:
                    if pr_line.request_state == "approved" and pr_line.product_qty > 0:
                        pr_amt = pr_line.estimated_cost
                        if pr_line.currency_id and pr_line.currency_id != order.company_id.currency_id:
                            pr_amt = pr_line.currency_id._convert(
                                pr_amt, order.company_id.currency_id, order.company_id, po_date
                            )
                        already_precommitted += pr_amt * min(1.0, line.product_qty / pr_line.product_qty)
                items.append({
                    "date": po_date,
                    "account": account,
                    "analytic_distribution": line.analytic_distribution,
                    "amount": amt,
                    "already_precommitted": already_precommitted,
                })
            BudgetLine._enforce_zgil_overrun_policy(order.company_id, items, order)
        return super().button_confirm()
