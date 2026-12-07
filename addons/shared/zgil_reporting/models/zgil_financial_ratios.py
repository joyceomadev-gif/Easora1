# -*- coding: utf-8 -*-
from odoo import fields, models, tools


class ZgilFinancialRatios(models.Model):
    _name = "zgil.financial.ratios"
    _description = "Financial Ratios & KPIs (RPT-17)"
    _auto = False

    company_id = fields.Many2one("res.company", string="Company", readonly=True)
    currency_id = fields.Many2one("res.currency", string="Currency", readonly=True)
    current_assets = fields.Float(string="Current Assets", readonly=True)
    current_liabilities = fields.Float(string="Current Liabilities", readonly=True)
    current_ratio = fields.Float(string="Current Ratio", readonly=True)
    revenue = fields.Float(string="Revenue", readonly=True)
    cogs = fields.Float(string="COGS", readonly=True)
    net_income = fields.Float(string="Net Income", readonly=True)
    gross_margin_pct = fields.Float(string="Gross Margin (%)", readonly=True)
    net_margin_pct = fields.Float(string="Net Margin (%)", readonly=True)
    inventory_value = fields.Float(string="Inventory Value", readonly=True)
    inventory_turnover = fields.Float(string="Inventory Turnover", readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(f"""
            CREATE OR REPLACE VIEW {self._table} AS (
                WITH gl AS (
                    SELECT
                        rc.id AS company_id,
                        rc.currency_id AS currency_id,
                        COALESCE(SUM(CASE WHEN aa.account_type IN ('asset_cash', 'asset_receivable', 'asset_current') THEN aml.balance ELSE 0 END), 0.0) AS current_assets,
                        COALESCE(SUM(CASE WHEN aa.account_type IN ('liability_payable', 'liability_current') THEN -aml.balance ELSE 0 END), 0.0) AS current_liabilities,
                        COALESCE(SUM(CASE WHEN aa.account_type IN ('income', 'income_other') THEN -aml.balance ELSE 0 END), 0.0) AS revenue,
                        COALESCE(SUM(CASE WHEN aa.account_type = 'expense_direct_cost' THEN aml.balance ELSE 0 END), 0.0) AS cogs,
                        COALESCE(SUM(CASE WHEN aa.account_type IN ('expense', 'expense_depreciation', 'expense_direct_cost') THEN aml.balance ELSE 0 END), 0.0) AS total_expenses
                    FROM res_company rc
                    LEFT JOIN account_move_line aml ON aml.company_id = rc.id AND aml.parent_state = 'posted'
                    LEFT JOIN account_account aa ON aa.id = aml.account_id
                    GROUP BY rc.id, rc.currency_id
                ),
                inv AS (
                    SELECT
                        sq.company_id,
                        COALESCE(SUM(sq.quantity * COALESCE((pp.standard_price ->> sq.company_id::text)::double precision, 0.0)), 0.0) AS inv_val
                    FROM stock_quant sq
                    JOIN stock_location sl ON sl.id = sq.location_id
                    JOIN product_product pp ON pp.id = sq.product_id
                    WHERE sl.usage = 'internal' AND sq.quantity > 0
                    GROUP BY sq.company_id
                )
                SELECT
                    gl.company_id AS id,
                    gl.company_id,
                    gl.currency_id,
                    gl.current_assets,
                    gl.current_liabilities,
                    CASE WHEN gl.current_liabilities > 0 THEN ROUND((gl.current_assets / gl.current_liabilities)::numeric, 2)::double precision ELSE 0.0 END AS current_ratio,
                    gl.revenue,
                    gl.cogs,
                    (gl.revenue - gl.total_expenses) AS net_income,
                    CASE WHEN gl.revenue > 0 THEN ROUND((((gl.revenue - gl.cogs) / gl.revenue) * 100.0)::numeric, 2)::double precision ELSE 0.0 END AS gross_margin_pct,
                    CASE WHEN gl.revenue > 0 THEN ROUND((((gl.revenue - gl.total_expenses) / gl.revenue) * 100.0)::numeric, 2)::double precision ELSE 0.0 END AS net_margin_pct,
                    COALESCE(inv.inv_val, 0.0) AS inventory_value,
                    CASE WHEN COALESCE(inv.inv_val, 0.0) > 0 THEN ROUND((gl.cogs / inv.inv_val)::numeric, 2)::double precision ELSE 0.0 END AS inventory_turnover
                FROM gl
                LEFT JOIN inv ON inv.company_id = gl.company_id
            )
        """)
