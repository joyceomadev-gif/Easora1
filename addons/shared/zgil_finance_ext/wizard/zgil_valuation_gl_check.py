# -*- coding: utf-8 -*-
from collections import defaultdict
from odoo import api, fields, models


class ZgilValuationGlCheck(models.TransientModel):
    _name = "zgil.valuation.gl.check"
    _description = "Inventory Valuation vs. GL Reconciliation Check"

    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
    )
    currency_id = fields.Many2one(related="company_id.currency_id")
    line_ids = fields.One2many(
        "zgil.valuation.gl.check.line",
        "check_id",
        string="Account Reconciliation Lines",
    )
    total_variance = fields.Monetary(
        string="Total Absolute Variance",
        currency_field="currency_id",
        compute="_compute_total_variance",
    )

    @api.depends("line_ids.variance")
    def _compute_total_variance(self):
        for rec in self:
            rec.total_variance = sum(abs(l.variance) for l in rec.line_ids)

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        company = self.env["res.company"].browse(res.get("company_id") or self.env.company.id)
        res["line_ids"] = [(0, 0, vals) for vals in self._compute_reconciliation_rows(company)]
        return res

    def action_refresh(self):
        self.ensure_one()
        self.line_ids.unlink()
        self.write({
            "line_ids": [(0, 0, vals) for vals in self._compute_reconciliation_rows(self.company_id)],
        })
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    @api.model
    def _compute_reconciliation_rows(self, company):
        valuation_by_account = defaultdict(float)
        accounts = self.env["account.account"]

        quants = self.env["stock.quant"].search([
            ("company_id", "=", company.id),
            ("location_id.usage", "=", "internal"),
            ("product_id.is_storable", "=", True),
        ])
        for quant in quants:
            acc = quant.product_id._get_product_accounts().get("stock_valuation")
            if not acc:
                continue
            accounts |= acc
            valuation_by_account[acc.id] += quant.value

        # Also include any stock valuation account configured on product categories
        categories = self.env["product.category"].with_company(company).search([])
        for categ in categories:
            acc = categ.property_stock_valuation_account_id
            if acc:
                accounts |= acc

        rows = []
        MoveLine = self.env["account.move.line"]
        for acc in accounts:
            aml_groups = MoveLine._read_group(
                domain=[
                    ("company_id", "=", company.id),
                    ("account_id", "=", acc.id),
                    ("parent_state", "=", "posted"),
                ],
                aggregates=["balance:sum"],
            )
            gl_balance = aml_groups[0][0] if aml_groups else 0.0
            val_total = valuation_by_account.get(acc.id, 0.0)
            variance = val_total - gl_balance
            rows.append({
                "account_id": acc.id,
                "valuation_total": val_total,
                "gl_balance": gl_balance,
                "variance": variance,
                "has_variance": not company.currency_id.is_zero(variance),
            })
        return rows


class ZgilValuationGlCheckLine(models.TransientModel):
    _name = "zgil.valuation.gl.check.line"
    _description = "Inventory Valuation vs. GL Check Line"

    check_id = fields.Many2one("zgil.valuation.gl.check", required=True, ondelete="cascade")
    currency_id = fields.Many2one(related="check_id.currency_id")
    account_id = fields.Many2one("account.account", string="Stock Valuation Account", required=True)
    valuation_total = fields.Monetary(string="Inventory Valuation", currency_field="currency_id")
    gl_balance = fields.Monetary(string="Posted GL Balance", currency_field="currency_id")
    variance = fields.Monetary(string="Variance (Val - GL)", currency_field="currency_id")
    has_variance = fields.Boolean(string="Has Variance")
