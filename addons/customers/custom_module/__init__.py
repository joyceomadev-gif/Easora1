# Customer-specific test module
from odoo import models, fields


class CustomerTest(models.Model):
    _name = "customer.test"
    _description = "Customer Test Record"

    name = fields.Char(string="Name", required=True)
    code = fields.Char(string="Code")
    active = fields.Boolean(string="Active", default=True)
