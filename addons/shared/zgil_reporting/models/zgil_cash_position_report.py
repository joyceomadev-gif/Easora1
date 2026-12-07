# -*- coding: utf-8 -*-
from odoo import fields, models, tools


class ZgilCashPositionReport(models.Model):
    _name = "zgil.cash.position.report"
    _description = "Consolidated Cash & Bank Position (CSH-12)"
    _auto = False
    _order = "company_id, journal_type, code"

    journal_id = fields.Many2one("account.journal", string="Journal", readonly=True)
    journal_type = fields.Selection(
        [("cash", "Cash"), ("bank", "Bank")],
        string="Type",
        readonly=True,
    )
    code = fields.Char(string="Code", readonly=True)
    account_id = fields.Many2one("account.account", string="GL Account", readonly=True)
    currency_id = fields.Many2one("res.currency", string="Currency", readonly=True)
    company_id = fields.Many2one("res.company", string="Company", readonly=True)
    debit_total = fields.Float(string="Total Inflows (Debit)", readonly=True)
    credit_total = fields.Float(string="Total Outflows (Credit)", readonly=True)
    balance = fields.Float(string="Current Balance", readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(f"""
            CREATE OR REPLACE VIEW {self._table} AS (
                SELECT
                    aj.id AS id,
                    aj.id AS journal_id,
                    aj.type AS journal_type,
                    aj.code AS code,
                    aj.default_account_id AS account_id,
                    COALESCE(aj.currency_id, rc.currency_id) AS currency_id,
                    aj.company_id AS company_id,
                    COALESCE(SUM(aml.debit), 0.0) AS debit_total,
                    COALESCE(SUM(aml.credit), 0.0) AS credit_total,
                    COALESCE(SUM(aml.balance), 0.0) AS balance
                FROM account_journal aj
                JOIN res_company rc ON rc.id = aj.company_id
                LEFT JOIN account_move_line aml
                    ON aml.account_id = aj.default_account_id
                    AND aml.company_id = aj.company_id
                    AND aml.parent_state = 'posted'
                WHERE aj.type IN ('cash', 'bank')
                  AND aj.active IS TRUE
                GROUP BY
                    aj.id,
                    aj.type,
                    aj.code,
                    aj.default_account_id,
                    aj.currency_id,
                    rc.currency_id,
                    aj.company_id
            )
        """)
