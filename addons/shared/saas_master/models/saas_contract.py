# -*- coding: utf-8 -*-
from odoo import models, fields, api, exceptions, _
import logging

_logger = logging.getLogger(__name__)

class SaasContract(models.Model):
    _name = "saas.contract"
    _description = "SaaS Customer Subscription Contract"
    _inherit = ["mail.thread", "mail.activity.mixin"]

    name = fields.Char(string="Contract Ref", required=True, copy=False, default="New")
    partner_id = fields.Many2one("res.partner", string="Customer", required=True)
    plan_id = fields.Many2one("saas.plan", string="Plan", required=True)
    tenant_id = fields.Many2one("saas.tenant", string="Provisioned Instance")
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("trial", "Trial"),
            ("open", "Active (Paid)"),
            ("suspended", "Suspended"),
            ("expired", "Expired"),
            ("cancelled", "Cancelled"),
        ],
        string="Contract Status",
        default="draft",
        tracking=True,
    )
    start_date = fields.Date(string="Start Date", default=fields.Date.today)
    next_invoice_date = fields.Date(string="Next Invoice Date")
    end_date = fields.Date(string="End / Expiry Date")
    user_limit = fields.Integer(string="Allowed Users", default=5)

    invoice_ids = fields.One2many("account.move", "saas_contract_id", string="Invoices")
    invoice_count = fields.Integer(compute="_compute_invoice_count", string="Invoice Count")

    @api.depends("invoice_ids")
    def _compute_invoice_count(self):
        for contract in self:
            contract.invoice_count = len(contract.invoice_ids)

    def action_view_invoices(self):
        self.ensure_one()
        return {
            "name": _("Customer Invoices"),
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "view_mode": "list,form",
            "domain": [("saas_contract_id", "=", self.id)],
            "context": {"default_saas_contract_id": self.id, "default_move_type": "out_invoice"},
        }

    def action_create_invoice(self):
        """Creates an account.move customer invoice for this contract subscription period"""
        self.ensure_one()
        journal = self.env["account.journal"].search([
            ("type", "=", "sale"),
            ("company_id", "=", self.env.company.id)
        ], limit=1)
        if not journal:
            raise exceptions.UserError(_("Please configure a customer sales journal before generating invoices."))

        income_account = journal.default_account_id or self.env["account.account"].search([
            ("account_type", "=", "income"),
            ("company_id", "=", self.env.company.id)
        ], limit=1)

        instance_name = self.tenant_id.subdomain if self.tenant_id else self.name
        invoice_vals = {
            "move_type": "out_invoice",
            "partner_id": self.partner_id.id,
            "journal_id": journal.id,
            "currency_id": self.env.company.currency_id.id,
            "invoice_date": fields.Date.today(),
            "saas_contract_id": self.id,
            "narration": f"SaaS Subscription: {self.plan_id.name} for instance {instance_name}",
            "invoice_line_ids": [
                (0, 0, {
                    "name": f"SaaS Subscription — {self.plan_id.name} ({self.plan_id.recurrence.capitalize()}) [{instance_name}]",
                    "quantity": 1.0,
                    "price_unit": self.plan_id.price,
                    "account_id": income_account.id if income_account else False,
                })
            ]
        }
        invoice = self.env["account.move"].create(invoice_vals)
        invoice.action_post()
        self.message_post(body=_(
            "Created customer invoice: <a href='#' data-oe-model='account.move' data-oe-id='%s'>%s</a> for %s %s"
        ) % (
            invoice.id, invoice.name, invoice.amount_total, self.env.company.currency_id.symbol or "$"
        ))

        # Deliver invoice notification email with link to customer billing portal
        if self.partner_id.email:
            template = self.env.ref("saas_master.mail_template_subscription_invoice", raise_if_not_found=False)
            if template:
                try:
                    template.send_mail(invoice.id, force_send=True)
                except Exception as e:
                    _logger.warning("Failed to send invoice template email: %s", e)
            else:
                subject = _("Your Easorar Subscription Invoice — %s") % invoice.name
                email_body = _(
                    "<p>Dear %s,</p>"
                    "<p>Your subscription invoice <strong>%s</strong> for <strong>%s %s</strong> is ready.</p>"
                    "<p>To view your invoice details and make a payment, please visit your "
                    "<a href='/my/invoices/%s'>Customer Billing Portal</a>.</p>"
                    "<p>Best regards,<br/>The Easorar Team</p>"
                ) % (
                    self.partner_id.name,
                    invoice.name,
                    invoice.amount_total,
                    self.env.company.currency_id.symbol or "$",
                    invoice.id,
                )
                try:
                    invoice.message_post(
                        body=email_body,
                        subject=subject,
                        partner_ids=[self.partner_id.id],
                        message_type="comment",
                        subtype_xmlid="mail.mt_comment",
                    )
                except Exception as e:
                    _logger.warning("Failed to dispatch invoice notification email to %s: %s", self.partner_id.email, e)

        return invoice

    def action_settle_payment(self, move=None):
        """Automatically called when an invoice linked to this contract is marked paid"""
        today = fields.Date.today()
        for contract in self:
            # Guard against double-renewal if the invoice was already settled
            if move and getattr(move, "saas_settled", False):
                _logger.warning("Invoice %s has already been settled for contract %s. Skipping duplicate renewal.", move.name, contract.name)
                continue

            # Advance end_date based on plan recurrence
            current_end = contract.end_date if contract.end_date and contract.end_date > today else today
            if contract.plan_id.recurrence == "yearly":
                new_end = fields.Date.add(current_end, years=1)
            else:
                new_end = fields.Date.add(current_end, days=30)

            contract.write({
                "state": "open",
                "end_date": new_end,
                "next_invoice_date": fields.Date.add(new_end, days=-3),
            })

            if move and hasattr(move, "saas_settled"):
                move.saas_settled = True

            # Resume tenant container if currently suspended
            if contract.tenant_id and contract.tenant_id.state in ("suspended", "expired"):
                try:
                    contract.tenant_id.action_resume()
                    _logger.info("Resumed suspended tenant %s following invoice payment", contract.tenant_id.name)
                except Exception as e:
                    _logger.error("Failed to auto-resume tenant %s: %s", contract.tenant_id.name, e)

            inv_name = move.name if move else "payment"
            contract.message_post(body=_(
                "Payment confirmed for %s. Subscription active until %s."
            ) % (inv_name, new_end))
            if contract.tenant_id:
                contract.tenant_id.message_post(body=_(
                    "Subscription renewed until %s following payment confirmation."
                ) % new_end)

    def write(self, vals):
        res = super().write(vals)
        if "end_date" in vals:
            for contract in self:
                if contract.tenant_id and contract.tenant_id.state in ("running", "suspended") and contract.end_date:
                    try:
                        agent_res = contract.tenant_id.server_id._send_agent_request(
                            "POST",
                            f"/tenants/{contract.tenant_id.tenant_id}/expiry",
                            json_payload={"expiry_date": contract.end_date.strftime("%Y-%m-%d")},
                            timeout=5,
                        )
                        if agent_res.status_code != 200:
                            _logger.error(
                                "Agent returned status %s syncing expiry date to tenant %s: %s",
                                agent_res.status_code, contract.tenant_id.name, agent_res.text
                            )
                    except Exception as e:
                        _logger.warning("Failed to sync new expiry date to tenant %s: %s", contract.tenant_id.name, e)
        return res

    @api.model
    def _cron_process_subscriptions(self):
        """Daily automated dunning cron:
        1. Generates renewal invoices 3 days before contract expiry and emails the customer.
        2. Suspends overdue paid contracts or expires un-converted trials past the 2-day grace period.
        3. Reconciles paid invoices and auto-resumes active tenants.
        """
        today = fields.Date.today()
        _logger.info("Running SaaS Subscription Expiration & Dunning Cron...")

        # 1. Renewal Invoicing (T-3 Days Warning)
        warning_date = fields.Date.add(today, days=3)
        expiring_soon = self.search([
            ("state", "in", ("trial", "open")),
            ("end_date", "<=", warning_date),
            ("end_date", ">=", today),
        ])
        for contract in expiring_soon:
            unpaid_invoices = contract.invoice_ids.filtered(
                lambda inv: inv.state == "posted" and inv.payment_state in ("not_paid", "partial")
            )
            if not unpaid_invoices:
                try:
                    inv = contract.action_create_invoice()
                    contract.message_post(body=_(
                        "Upcoming subscription renewal on %s. Generated renewal invoice: %s and emailed customer."
                    ) % (contract.end_date, inv.name))
                    _logger.info("Generated renewal invoice %s for contract %s", inv.name, contract.name)
                except Exception as e:
                    _logger.warning("Failed to auto-generate renewal invoice for contract %s: %s", contract.name, e)

        # 2. Suspension / Expiry after 2-Day Grace Period
        grace_limit = fields.Date.add(today, days=-2)
        overdue_contracts = self.search([
            ("state", "in", ("trial", "open")),
            ("end_date", "<", grace_limit),
        ])
        for contract in overdue_contracts:
            # Check if any paid invoice exists that was not yet settled
            settled = False
            unsettled_paid_invoices = contract.invoice_ids.filtered(
                lambda i: i.state == "posted" and i.payment_state == "paid" and not getattr(i, "saas_settled", False)
            )
            for inv in unsettled_paid_invoices:
                contract.action_settle_payment(inv)
                settled = True
                break

            if not settled:
                # Distinguish trial expiration from active paid subscription suspension
                if contract.state == "trial":
                    _logger.info("Trial contract %s expired beyond grace period. Setting expired...", contract.name)
                    contract.state = "expired"
                    msg = _("Free trial expired (grace period ended on %s). Instance suspended.") % grace_limit
                else:
                    _logger.info("Paid contract %s overdue beyond grace period. Setting suspended...", contract.name)
                    contract.state = "suspended"
                    msg = _("Instance suspended due to overdue subscription (grace period ended on %s).") % grace_limit

                if contract.tenant_id and contract.tenant_id.state == "running":
                    try:
                        contract.tenant_id.action_suspend()
                        contract.message_post(body=msg)
                    except Exception as e:
                        _logger.error("Failed to suspend tenant %s: %s", contract.tenant_id.name, e)
