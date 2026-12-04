from datetime import timedelta

from odoo import api, fields, models

# (name, city, [(days_overdue, amount, in_foreign_currency)]); negative days = not yet due
DEMO_CUSTOMERS = [
    ('Deccan Fabrics Pvt Ltd', 'Hyderabad', [(-10, 52000, False)]),
    ('Malabar Spice Traders', 'Kochi', [(6, 38400, False)]),
    ('Konkan Marine Supplies', 'Ratnagiri', [(22, 91000, False), (-3, 15000, False)]),
    ('Awadh Leather Works', 'Lucknow', [(47, 64500, False)]),
    ('Vidarbha Cotton Mills', 'Nagpur', [(72, 143000, False), (12, 20000, False)]),
    ('Sundarbans Honey Co', 'Kolkata', [(118, 36700, False)]),
    ('Malwa Agro Equipments', 'Indore', [(95, 58200, False)]),
    ('Pearl Coast Exports', 'Chennai', [(35, 1800, True), (8, 1200, True)]),
]


class CustomerStatementDemoLoader(models.AbstractModel):
    _name = 'customer.statement.demo.loader'
    _description = 'Customer Statement Demo Data Loader'

    @api.model
    def _load_demo(self):
        company = self.env.company
        journal = self.env['account.journal'].search([('type', '=', 'sale'), ('company_id', '=', company.id)], limit=1)
        if not journal or not self.env['account.account'].search_count(
                [('account_type', '=', 'asset_receivable'), ('company_ids', 'in', company.id)]):
            return  # no chart of accounts installed: nothing to invoice
        today = fields.Date.context_today(self)
        foreign = self.env.ref('base.EUR' if company.currency_id.name == 'USD' else 'base.USD')
        foreign.active = True
        company.cs_payment_instructions = (
            "Please pay by bank transfer to Viyug Demo Bank, A/C 0000 1111 2222, IFSC DEMO0000001. "
            "Quote the invoice number as the payment reference.")
        partners = {}
        for name, city, invoices in DEMO_CUSTOMERS:
            partner = self.env['res.partner'].create({
                'name': name, 'city': city, 'is_company': True,
                'email': name.split()[0].lower() + '@example.com',
                'country_id': self.env.ref('base.in').id,
            })
            partners[name] = partner
            for days, amount, is_foreign in invoices:
                due = today - timedelta(days=days)
                self.env['account.move'].create({
                    'move_type': 'out_invoice', 'partner_id': partner.id, 'journal_id': journal.id,
                    'invoice_date': due - timedelta(days=30), 'invoice_date_due': due,
                    'currency_id': (foreign if is_foreign else company.currency_id).id,
                    'invoice_line_ids': [(0, 0, {'name': 'Supply of goods', 'quantity': 1,
                                                 'price_unit': amount, 'tax_ids': [(5,)]})],
                }).action_post()
        self.env['account.move'].create({
            'move_type': 'out_refund', 'partner_id': partners['Awadh Leather Works'].id, 'journal_id': journal.id,
            'invoice_date': today - timedelta(days=3),
            'invoice_line_ids': [(0, 0, {'name': 'Return of damaged goods', 'quantity': 1,
                                         'price_unit': 8000, 'tax_ids': [(5,)]})],
        }).action_post()
        bank = self.env['account.journal'].search([('type', 'in', ('bank', 'cash')), ('company_id', '=', company.id)], limit=1)
        if bank:
            self.env['account.payment'].create({
                'payment_type': 'inbound', 'partner_type': 'customer', 'partner_id': partners['Malwa Agro Equipments'].id,
                'amount': 10000, 'journal_id': bank.id, 'date': today - timedelta(days=2),
            }).action_post()
