# -*- coding: utf-8 -*-
from odoo import fields, models, tools


class ZgilManagementKpi(models.Model):
    _name = "zgil.management.kpi"
    _description = "Management KPI Snapshot (RPT-20)"
    _auto = False

    company_id = fields.Many2one("res.company", string="Company", readonly=True)
    currency_id = fields.Many2one("res.currency", string="Currency", readonly=True)
    cash_balance = fields.Float(string="Total Cash & Bank", readonly=True)
    ar_balance = fields.Float(string="Accounts Receivable", readonly=True)
    ap_balance = fields.Float(string="Accounts Payable", readonly=True)
    revenue_mtd = fields.Float(string="Revenue (MTD)", readonly=True)
    expense_mtd = fields.Float(string="Expenses (MTD)", readonly=True)
    pos_sales_today = fields.Float(string="POS Sales (Today)", readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(f"""
            CREATE OR REPLACE VIEW {self._table} AS (
                SELECT
                    rc.id AS id,
                    rc.id AS company_id,
                    rc.currency_id AS currency_id,
                    COALESCE((
                        SELECT SUM(aml.balance)
                        FROM account_move_line aml
                        JOIN account_account aa ON aa.id = aml.account_id
                        WHERE aml.company_id = rc.id
                          AND aml.parent_state = 'posted'
                          AND aa.account_type = 'asset_cash'
                    ), 0.0) AS cash_balance,
                    COALESCE((
                        SELECT SUM(aml.balance)
                        FROM account_move_line aml
                        JOIN account_account aa ON aa.id = aml.account_id
                        WHERE aml.company_id = rc.id
                          AND aml.parent_state = 'posted'
                          AND aa.account_type = 'asset_receivable'
                    ), 0.0) AS ar_balance,
                    COALESCE((
                        SELECT SUM(-aml.balance)
                        FROM account_move_line aml
                        JOIN account_account aa ON aa.id = aml.account_id
                        WHERE aml.company_id = rc.id
                          AND aml.parent_state = 'posted'
                          AND aa.account_type = 'liability_payable'
                    ), 0.0) AS ap_balance,
                    COALESCE((
                        SELECT SUM(-aml.balance)
                        FROM account_move_line aml
                        JOIN account_account aa ON aa.id = aml.account_id
                        WHERE aml.company_id = rc.id
                          AND aml.parent_state = 'posted'
                          AND aa.account_type IN ('income', 'income_other')
                          AND aml.date >= DATE_TRUNC('month', CURRENT_DATE)
                    ), 0.0) AS revenue_mtd,
                    COALESCE((
                        SELECT SUM(aml.balance)
                        FROM account_move_line aml
                        JOIN account_account aa ON aa.id = aml.account_id
                        WHERE aml.company_id = rc.id
                          AND aml.parent_state = 'posted'
                          AND aa.account_type IN ('expense', 'expense_depreciation', 'expense_direct_cost')
                          AND aml.date >= DATE_TRUNC('month', CURRENT_DATE)
                    ), 0.0) AS expense_mtd,
                    COALESCE((
                        SELECT SUM(po.amount_total)
                        FROM pos_order po
                        WHERE po.company_id = rc.id
                          AND po.state IN ('paid', 'done', 'invoiced')
                          AND DATE(po.date_order) = CURRENT_DATE
                    ), 0.0) AS pos_sales_today
                FROM res_company rc
            )
        """)
