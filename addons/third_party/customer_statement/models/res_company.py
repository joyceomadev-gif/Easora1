from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    cs_payment_instructions = fields.Text(string='Statement Payment Instructions')
