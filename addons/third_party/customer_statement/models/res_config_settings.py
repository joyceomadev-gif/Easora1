from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    cs_payment_instructions = fields.Text(related='company_id.cs_payment_instructions', readonly=False)
