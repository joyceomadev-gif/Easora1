from odoo import _, api, fields, models
from odoo.fields import Domain

from ..services import aging as aging_service
from ..services import statement as statement_service


class ResPartner(models.Model):
    _inherit = 'res.partner'

    cs_currency_id = fields.Many2one('res.currency', compute='_compute_cs_aging')
    cs_overdue_amount = fields.Monetary(string='Overdue Balance', compute='_compute_cs_aging', currency_field='cs_currency_id')
    cs_overdue_count = fields.Integer(string='Overdue Invoices', compute='_compute_cs_aging')
    cs_aging_current = fields.Monetary(string='Current', compute='_compute_cs_aging', currency_field='cs_currency_id')
    cs_aging_1_30 = fields.Monetary(string='1-30', compute='_compute_cs_aging', currency_field='cs_currency_id')
    cs_aging_31_60 = fields.Monetary(string='31-60', compute='_compute_cs_aging', currency_field='cs_currency_id')
    cs_aging_61_90 = fields.Monetary(string='61-90', compute='_compute_cs_aging', currency_field='cs_currency_id')
    cs_aging_90_plus = fields.Monetary(string='90+', compute='_compute_cs_aging', currency_field='cs_currency_id')
    cs_aging_total = fields.Monetary(string='Total', compute='_compute_cs_aging', currency_field='cs_currency_id')

    def _cs_receivable_domain(self, company=None):
        """Posted receivable items of ``self``'s commercial partners."""
        ids = [p.commercial_partner_id._origin.id for p in self]
        return Domain([
            ('company_id', '=', (company or self.env.company).id),
            ('account_type', '=', 'asset_receivable'),
            ('parent_state', '=', 'posted'),
            ('partner_id', 'in', [i for i in ids if i]),
        ])

    def _cs_open_rows(self, company=None):
        """Open receivable items as plain rows for the aging service."""
        company = company or self.env.company
        domain = self._cs_receivable_domain(company) & Domain([('reconciled', '=', False), ('amount_residual', '!=', 0)])
        return [{
            'partner_id': aml.partner_id.id,
            'move_id': aml.move_id.id,
            'due_date': aml.date_maturity or aml.date,
            'amount': aml.amount_residual,
            'amount_currency': aml.amount_residual_currency,
            'currency': aml.currency_id.name,
            'is_company_currency': aml.currency_id == company.currency_id,
        } for aml in self.env['account.move.line'].search_fetch(domain, [
            'partner_id', 'move_id', 'date_maturity', 'date', 'amount_residual',
            'amount_residual_currency', 'currency_id'])]

    @api.depends_context('company')
    def _compute_cs_aging(self):
        company = self.env.company
        result = aging_service.compute_aging(self._cs_open_rows(company), fields.Date.context_today(self))
        for partner in self:
            res = result.get(partner.commercial_partner_id._origin.id)
            buckets = res['buckets'] if res else aging_service.empty_buckets()
            partner.cs_currency_id = company.currency_id
            partner.cs_overdue_amount = res['overdue'] if res else 0.0
            partner.cs_overdue_count = res['overdue_count'] if res else 0
            partner.cs_aging_current = buckets['current']
            partner.cs_aging_1_30 = buckets['d1_30']
            partner.cs_aging_31_60 = buckets['d31_60']
            partner.cs_aging_61_90 = buckets['d61_90']
            partner.cs_aging_90_plus = buckets['d90']
            partner.cs_aging_total = res['total'] if res else 0.0

    def _cs_statement(self, date_from=False, date_to=False):
        """Statement data (opening, lines with running balance, closing) for one customer."""
        self.ensure_one()
        company = self.env.company
        date_to = date_to or fields.Date.context_today(self)
        date_from = date_from or fields.Date.subtract(date_to, months=12)
        AML = self.env['account.move.line']
        base = self._cs_receivable_domain(company)
        opening = AML._read_group(base & Domain('date', '<', date_from), [], ['balance:sum'])[0][0] or 0.0
        lines = []
        for aml in AML.search(base & Domain('date', '>=', date_from) & Domain('date', '<=', date_to), order='date, id'):
            move = aml.move_id
            if move.move_type == 'out_invoice':
                kind = _("Invoice")
            elif move.move_type == 'out_refund':
                kind = _("Credit note")
            elif move.origin_payment_id:
                kind = _("Payment")
            else:
                kind = _("Entry")
            foreign = aml.currency_id != company.currency_id
            lines.append({
                'date': aml.date,
                'document': move.name or aml.name or '',
                'kind': kind,
                'due_date': aml.date_maturity if aml.debit else False,
                'debit': aml.debit,
                'credit': aml.credit,
                'foreign': "%s %s" % (aml.currency_id.name, '{:,.2f}'.format(aml.amount_currency)) if foreign else '',
            })
        lines, closing, debit, credit = statement_service.build_statement(opening, lines)
        return {'date_from': date_from, 'date_to': date_to, 'opening': opening, 'lines': lines,
                'closing': closing, 'debit': debit, 'credit': credit}

    def action_cs_overdue_items(self):
        self.ensure_one()
        today = fields.Date.context_today(self)
        return {
            'type': 'ir.actions.act_window', 'name': _("Overdue Items"), 'res_model': 'account.move.line',
            'view_mode': 'list,form', 'views': [(False, 'list'), (False, 'form')],
            'domain': self._cs_receivable_domain() & Domain([('reconciled', '=', False), ('date_maturity', '<', today)]),
        }

    def action_cs_statement(self):
        return {
            'type': 'ir.actions.act_window', 'name': _("Customer Statement"),
            'res_model': 'customer.statement.wizard', 'view_mode': 'form', 'target': 'new',
            'context': {'default_partner_ids': self.ids},
        }
