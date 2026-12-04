{
    'name': 'Account Statement & Customer Statement PDF: Receivables Aging (Community)',
    'version': '19.0.1.0.1',
    'category': 'Accounting/Accounting',
    'summary': 'Customer statement PDF with running balance, receivables aging report and statement by email. Free, works on Community. Keywords: customer statements, customer statement of account, statement of account, account statements, SOA, partner statements, customer ledger statements, running balance, aging reports, receivables aging, aged receivables, AR aging, overdue invoices, email statements, ageing report, receivables ageing, aged debtors, debtors ageing.',
    'description': """
Customer Statement & Receivables Aging
======================================

Odoo Community has no customer statement or aging report. This free app adds them.

* Receivables aging per customer: current, 1-30, 31-60, 61-90 and 90+ days overdue, by due date, in company currency. Credits are netted per bucket.
* Customer statement PDF: opening balance, one line per invoice, credit note and payment with due date, debit, credit and running balance, closing balance, aging summary and your payment instructions.
* Print from the customer form or from a customer list (one or many). Optional date range.
* Send the statement by email with the PDF attached, logged in the customer chatter.
* Overdue smart button and an aging table on the customer form.
* Receivables Aging report (list and pivot) with Excel export.
* Two roles: Statement User and Statement Manager. Multi-company safe.
""",
    'author': 'Viyug Infotech',
    'support': 'support@viyuginfotech.com',
    'website': 'https://viyuginfotech.com',
    'license': 'LGPL-3',
    'depends': ['account', 'mail'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'security/ir_rule.xml',
        'report/statement_report.xml',
        'data/mail_template.xml',
        'views/statement_wizard_views.xml',
        'views/aging_report_views.xml',
        'views/res_partner_views.xml',
        'views/res_config_settings_views.xml',
        'views/menus.xml',
    ],
    'demo': ['demo/demo_data.xml'],
    'images': ['static/description/cover.gif'],
    'installable': True,
    'application': False,
}
