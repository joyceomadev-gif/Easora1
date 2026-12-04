from odoo import api, fields, models

from ..services import aging


class ReportCustomerStatement(models.AbstractModel):
    _name = 'report.customer_statement.report_customer_statement'
    _description = 'Customer Statement Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        ctx = self.env.context
        date_from = fields.Date.to_date(data.get('date_from') or ctx.get('cs_date_from') or False)
        date_to = fields.Date.to_date(data.get('date_to') or ctx.get('cs_date_to') or False) \
            or fields.Date.context_today(self)
        partners = self.env['res.partner'].browse(docids)
        company = self.env.company
        statements = {}
        for partner in partners:
            statement = partner._cs_statement(date_from, date_to)
            result = aging.compute_aging(partner._cs_open_rows(company), date_to).get(partner.commercial_partner_id.id)
            statement['aging'] = result or {'buckets': aging.empty_buckets(), 'total': 0.0, 'foreign': {}}
            statements[partner.id] = statement
        return {'doc_ids': docids, 'doc_model': 'res.partner', 'docs': partners, 'company': company,
                'statements': statements, 'date_to': date_to}
