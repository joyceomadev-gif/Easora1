from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.tests import tagged

GROUP_USER = 'customer_statement.group_cs_user'
GROUP_MANAGER = 'customer_statement.group_cs_manager'


@tagged('post_install', '-at_install')
class TestCustomerStatement(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company_2_data = cls.setup_other_company()
        cls.company_2 = cls.company_2_data['company']
        cls.today = fields.Date.context_today(cls.env['res.partner'])
        cls.journal = cls.company_data['default_journal_sale']
        Users = cls.env['res.users'].with_context(no_reset_password=True)
        cls.cs_user = Users.create({'name': 'CS User', 'login': 'cs_user', 'email': 'cs_user@example.com',
                                    'group_ids': [Command.set([cls.env.ref(GROUP_USER).id])]})
        cls.cs_manager = Users.create({'name': 'CS Manager', 'login': 'cs_manager', 'email': 'cs_mgr@example.com',
                                       'group_ids': [Command.set([cls.env.ref(GROUP_MANAGER).id])]})
        cls.plain_user = Users.create({'name': 'Plain', 'login': 'cs_plain', 'email': 'cs_plain@example.com',
                                       'group_ids': [Command.set([cls.env.ref('base.group_user').id])]})

    @classmethod
    def _partner(cls, name, email=True):
        return cls.env['res.partner'].create({
            'name': name, 'email': '%s@example.com' % name.lower().replace(' ', '') if email else False})

    @classmethod
    def _invoice(cls, partner, days_overdue, amount, move_type='out_invoice', currency=None, journal=None):
        due = cls.today - timedelta(days=days_overdue)
        journal = journal or cls.journal
        move = cls.env['account.move'].with_company(journal.company_id).create({
            'move_type': move_type, 'partner_id': partner.id, 'journal_id': journal.id,
            'invoice_date': due - timedelta(days=30) if move_type == 'out_invoice' else due,
            'invoice_date_due': due if move_type == 'out_invoice' else False,
            'currency_id': (currency or journal.company_id.currency_id).id,
            'invoice_line_ids': [Command.create({'name': 'Goods', 'quantity': 1, 'price_unit': amount, 'tax_ids': [Command.clear()]})],
        })
        move.action_post()
        cls.env.flush_all()  # the aging view is plain SQL: pending writes must reach the database
        return move

    def _aging(self, partner):
        partner.invalidate_recordset()
        return {k: partner[k] for k in ('cs_aging_current', 'cs_aging_1_30', 'cs_aging_31_60',
                                        'cs_aging_61_90', 'cs_aging_90_plus', 'cs_aging_total',
                                        'cs_overdue_amount', 'cs_overdue_count')}

    def test_partner_aging_buckets(self):
        p = self._partner('Bucket Co')
        for days, amount in ((-5, 100), (1, 200), (30, 300), (31, 400), (61, 500), (91, 600)):
            self._invoice(p, days, amount)
        self.assertEqual(self._aging(p), {
            'cs_aging_current': 100, 'cs_aging_1_30': 500, 'cs_aging_31_60': 400, 'cs_aging_61_90': 500,
            'cs_aging_90_plus': 600, 'cs_aging_total': 2100, 'cs_overdue_amount': 2000, 'cs_overdue_count': 5})

    def test_credit_note_netted_in_its_bucket(self):
        p = self._partner('Credit Co')
        self._invoice(p, 20, 1000)
        self._invoice(p, 20, 250, move_type='out_refund')
        res = self._aging(p)
        self.assertEqual(res['cs_aging_1_30'], 750)
        self.assertEqual(res['cs_overdue_amount'], 750)
        self.assertEqual(res['cs_overdue_count'], 1)

    def test_reconciled_invoice_is_not_open(self):
        p = self._partner('Paid Co')
        inv = self._invoice(p, 10, 500)
        self.env['account.payment.register'].with_context(active_model='account.move', active_ids=inv.ids).create({}).action_create_payments()
        self.assertEqual(self._aging(p)['cs_aging_total'], 0)
        self.assertEqual(self._aging(p)['cs_overdue_count'], 0)

    def test_foreign_currency_invoice(self):
        code = 'USD' if self.company.currency_id.name == 'EUR' else 'EUR'
        foreign = self.setup_other_currency(code, rates=[('1900-01-01', 0.5)])
        p = self._partner('Foreign Co')
        self._invoice(p, 15, 1000, currency=foreign)
        self.assertEqual(self._aging(p)['cs_aging_1_30'], 2000)  # company currency
        statement = p._cs_statement()
        self.assertEqual(statement['closing'], 2000)
        self.assertIn('%s 1,000.00' % code, statement['lines'][0]['foreign'])
        html = self.env['ir.actions.report']._render_qweb_html('customer_statement.action_report_customer_statement', p.ids)[0].decode()
        self.assertIn('%s 1,000.00' % code, html)

    def test_statement_running_balance_and_totals(self):
        p = self._partner('Running Co')
        self._invoice(p, 100, 700)  # invoice dated 130 days ago: before the window
        self._invoice(p, 40, 300)
        self._invoice(p, 10, 200)
        self._invoice(p, 5, 50, move_type='out_refund')
        st = p._cs_statement(self.today - timedelta(days=90), self.today)
        self.assertEqual(st['opening'], 700)
        self.assertEqual([l['balance'] for l in st['lines']], [1000, 1200, 1150])
        self.assertEqual([l['kind'] for l in st['lines']], ['Invoice', 'Invoice', 'Credit note'])
        self.assertEqual((st['debit'], st['credit'], st['closing']), (500, 50, 1150))
        # an earlier statement date leaves later documents out
        st = p._cs_statement(self.today - timedelta(days=90), self.today - timedelta(days=45))
        self.assertEqual(st['closing'], 1000)

    def test_payment_line_and_default_window(self):
        p = self._partner('Payment Co')
        self._invoice(p, 20, 900)
        payment = self.env['account.payment'].create({
            'payment_type': 'inbound', 'partner_type': 'customer', 'partner_id': p.id, 'amount': 400,
            'journal_id': self.company_data['default_journal_bank'].id, 'date': self.today})
        payment.action_post()
        st = p._cs_statement()
        self.assertEqual(st['date_from'], fields.Date.subtract(self.today, months=12))
        self.assertEqual([l['kind'] for l in st['lines']], ['Invoice', 'Payment'])
        self.assertEqual(st['closing'], 500)
        self.assertEqual(self._aging(p)['cs_aging_total'], 500)

    def test_report_renders_numbers(self):
        p = self._partner('Render Co')
        self.company.cs_payment_instructions = 'Pay to Bank XYZ'
        self._invoice(p, 12, 1234)
        values = self.env['report.customer_statement.report_customer_statement']._get_report_values(p.ids)
        self.assertEqual(values['statements'][p.id]['aging']['buckets']['d1_30'], 1234)
        html = self.env['ir.actions.report']._render_qweb_html('customer_statement.action_report_customer_statement', p.ids)[0].decode()
        for text in ('Render Co', '1,234.00', 'Opening balance', 'Closing balance', 'Aging summary', 'Pay to Bank XYZ'):
            self.assertIn(text, html)

    def test_contact_uses_commercial_partner(self):
        company = self._partner('Parent Co')
        contact = self.env['res.partner'].create({'name': 'Billing Contact', 'parent_id': company.id})
        self._invoice(company, 10, 300)
        contact.invalidate_recordset()
        self.assertEqual(contact.cs_aging_1_30, 300)

    def test_send_email_creates_mail_with_attachment_and_chatter(self):
        p = self._partner('Mail Co')
        self._invoice(p, 10, 300)
        wizard = self.env['customer.statement.wizard'].with_user(self.cs_user).create({'partner_ids': [Command.set(p.ids)]})
        wizard.action_send()
        mail = self.env['mail.mail'].search([('recipient_ids', 'in', p.id)])
        self.assertEqual(len(mail), 1)
        self.assertIn('statement', mail.subject.lower())
        self.assertTrue(mail.attachment_ids)
        self.assertIn('Statement', mail.attachment_ids[0].name)
        self.assertTrue(p.message_ids.filtered(lambda m: 'statement sent' in (m.body or '').lower()))

    def test_send_requires_an_email_address(self):
        p = self._partner('No Mail Co', email=False)
        wizard = self.env['customer.statement.wizard'].with_user(self.cs_user).create({'partner_ids': [Command.set(p.ids)]})
        with self.assertRaises(UserError):
            wizard.action_send()

    def test_bulk_send_is_manager_only(self):
        ps = self._partner('Bulk One') | self._partner('Bulk Two')
        for p in ps:
            self._invoice(p, 3, 100)
        wizard = self.env['customer.statement.wizard'].with_user(self.cs_user).create({'partner_ids': [Command.set(ps.ids)]})
        with self.assertRaises(AccessError):
            wizard.action_send()
        wizard = self.env['customer.statement.wizard'].with_user(self.cs_manager).create({'partner_ids': [Command.set(ps.ids)]})
        wizard.action_send()
        self.assertEqual(self.env['mail.mail'].search_count([('recipient_ids', 'in', ps.ids)]), 2)

    def test_print_action_carries_dates(self):
        p = self._partner('Print Co')
        wizard = self.env['customer.statement.wizard'].with_user(self.cs_user).create({
            'partner_ids': [Command.set(p.ids)], 'date_from': self.today - timedelta(days=30), 'date_to': self.today})
        action = wizard.action_print()
        self.assertEqual(action['report_name'], 'customer_statement.report_customer_statement')
        self.assertEqual(action['data']['date_from'], fields.Date.to_string(self.today - timedelta(days=30)))

    def test_rights_user_vs_manager(self):
        p = self._partner('Rights Co')
        self._invoice(p, 10, 100)
        Aging = self.env['customer.statement.aging']
        with self.assertRaises(AccessError):
            Aging.with_user(self.plain_user).search([])
        for user in (self.cs_user, self.cs_manager):
            self.assertTrue(Aging.with_user(user).search([('partner_id', '=', p.id)]))
        with self.assertRaises(AccessError):
            Aging.with_user(self.cs_user).search([], limit=1).write({'total': 1})
        self.assertTrue(self.cs_manager.has_group(GROUP_USER))
        self.assertFalse(self.cs_user.has_group(GROUP_MANAGER))

    def test_multi_company_isolation(self):
        p = self._partner('Shared Customer')
        self._invoice(p, 10, 100)
        other_journal = self.company_2_data['default_journal_sale']
        self._invoice(p, 10, 777, journal=other_journal)
        Aging = self.env['customer.statement.aging']
        user = self.cs_user  # allowed in the main company only
        row = Aging.with_user(user).search([('partner_id', '=', p.id)])
        self.assertEqual(row.company_id, self.company)
        self.assertEqual(row.total, 100)
        self.cs_manager.company_ids |= self.company_2
        both = Aging.with_user(self.cs_manager).with_context(allowed_company_ids=(self.company | self.company_2).ids)
        rows = both.search([('partner_id', '=', p.id)])
        self.assertEqual(sorted(rows.mapped('total')), [100, 777])
        # the partner figures follow the current company
        self.assertEqual(self._aging(p)['cs_aging_total'], 100)
        self.assertEqual(p.with_company(self.company_2).cs_aging_total, 777)

    def test_aging_report_matches_partner_figures(self):
        p = self._partner('Report Co')
        for days, amount in ((-3, 10), (15, 20), (45, 30), (75, 40), (120, 50)):
            self._invoice(p, days, amount)
        self._invoice(p, 15, 5, move_type='out_refund')
        row = self.env['customer.statement.aging'].with_user(self.cs_manager).search([('partner_id', '=', p.id), ('company_id', '=', self.company.id)])
        res = self._aging(p)
        self.assertEqual(
            [row.not_due, row.d1_30, row.d31_60, row.d61_90, row.d90, row.total, row.overdue],
            [res['cs_aging_current'], res['cs_aging_1_30'], res['cs_aging_31_60'], res['cs_aging_61_90'],
             res['cs_aging_90_plus'], res['cs_aging_total'], res['cs_overdue_amount']])
        self.assertEqual((row.d1_30, row.total), (15, 145))

    def test_aging_report_excel_export(self):
        p = self._partner('Export Co')
        self._invoice(p, 15, 80)
        row = self.env['customer.statement.aging'].with_user(self.cs_manager).search([('partner_id', '=', p.id)])
        data = row.export_data(['partner_id/name', 'd1_30', 'total'])['datas']
        self.assertEqual(data, [['Export Co', 80.0, 80.0]])

    def test_overdue_button_action(self):
        p = self._partner('Button Co')
        self._invoice(p, 10, 100)
        self._invoice(p, -10, 50)
        action = p.action_cs_overdue_items()
        self.assertEqual(self.env['account.move.line'].search_count(action['domain']), 1)
        self.assertEqual(p.action_cs_statement()['context']['default_partner_ids'], p.ids)

    def test_statement_and_follow_up_coexist(self):
        installed = self.env['ir.module.module'].search([('name', '=', 'overdue_followup'), ('state', '=', 'installed')])
        if not installed:
            self.skipTest('overdue_followup is not installed')
        p = self._partner('Both Co')
        self._invoice(p, 25, 640)
        render = self.env['ir.actions.report']._render_qweb_html
        mine = render('customer_statement.action_report_customer_statement', p.ids)[0].decode()
        paid = render('overdue_followup.action_report_statement', p.ids)[0].decode()
        for html in (mine, paid):
            self.assertIn('Both Co', html)
            self.assertIn('640.00', html)
        self.assertNotEqual(
            self.env.ref('customer_statement.action_report_customer_statement'),
            self.env.ref('overdue_followup.action_report_statement'))
        self.assertTrue(self.env.ref('customer_statement.mail_template_customer_statement'))
        # no field of one module is declared by the other
        for name in ('cs_overdue_amount', 'followup_overdue_amount'):
            self.assertIn(name, self.env['res.partner']._fields)
