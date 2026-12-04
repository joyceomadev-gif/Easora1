from odoo import fields, models
from odoo.tools import SQL


class CustomerStatementAging(models.Model):
    _name = 'customer.statement.aging'
    _description = 'Receivables Aging'
    _auto = False
    _rec_name = 'partner_id'
    _order = 'overdue desc, partner_id'

    partner_id = fields.Many2one('res.partner', string='Customer', readonly=True)
    company_id = fields.Many2one('res.company', string='Company', readonly=True)
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id')
    not_due = fields.Monetary(string='Current', currency_field='currency_id', readonly=True)
    d1_30 = fields.Monetary(string='1-30', currency_field='currency_id', readonly=True)
    d31_60 = fields.Monetary(string='31-60', currency_field='currency_id', readonly=True)
    d61_90 = fields.Monetary(string='61-90', currency_field='currency_id', readonly=True)
    d90 = fields.Monetary(string='90+', currency_field='currency_id', readonly=True)
    overdue = fields.Monetary(string='Overdue', currency_field='currency_id', readonly=True)
    total = fields.Monetary(string='Total', currency_field='currency_id', readonly=True)

    @property
    def _table_query(self):
        # Same rules as services/aging.py: open posted receivable items, bucketed by due date as of today.
        today = fields.Date.context_today(self)
        return SQL("""
            SELECT MIN(l.id) AS id, l.partner_id, l.company_id,
                   SUM(CASE WHEN l.days <= 0 THEN l.res ELSE 0 END) AS not_due,
                   SUM(CASE WHEN l.days BETWEEN 1 AND 30 THEN l.res ELSE 0 END) AS d1_30,
                   SUM(CASE WHEN l.days BETWEEN 31 AND 60 THEN l.res ELSE 0 END) AS d31_60,
                   SUM(CASE WHEN l.days BETWEEN 61 AND 90 THEN l.res ELSE 0 END) AS d61_90,
                   SUM(CASE WHEN l.days > 90 THEN l.res ELSE 0 END) AS d90,
                   SUM(CASE WHEN l.days > 0 THEN l.res ELSE 0 END) AS overdue,
                   SUM(l.res) AS total
              FROM (SELECT aml.id, aml.partner_id, aml.company_id, aml.amount_residual AS res,
                           (%s::date - COALESCE(aml.date_maturity, aml.date)) AS days
                      FROM account_move_line aml
                      JOIN account_account acc ON acc.id = aml.account_id
                     WHERE acc.account_type = 'asset_receivable'
                       AND aml.parent_state = 'posted'
                       AND NOT aml.reconciled
                       AND aml.amount_residual != 0
                       AND aml.partner_id IS NOT NULL) l
             GROUP BY l.partner_id, l.company_id
        """, today)
