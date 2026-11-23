# -*- coding: utf-8 -*-
from odoo import models, fields

class SaasPlan(models.Model):
    _name = "saas.plan"
    _description = "SaaS Subscription Plan"
    _inherit = ["mail.thread"]

    name = fields.Char(string="Plan Name", required=True, tracking=True)
    code = fields.Char(string="Plan Code", required=True)
    price = fields.Float(string="Monthly Price", default=49.0, tracking=True)
    recurrence = fields.Selection(
        [("monthly", "Monthly"), ("yearly", "Yearly")],
        string="Billing Recurrence",
        default="monthly",
        required=True,
    )
    included_users = fields.Integer(string="Included Internal Users", default=5)
    max_users = fields.Integer(string="Maximum Allowed Users", default=20)
    trial_days = fields.Integer(string="Trial Days", default=14)
    template_db = fields.Char(string="Template DB Name", default="odoo_template_retail")
    module_names = fields.Char(
        string="Bundled Modules",
        help="Comma-separated module technical names (e.g. chicken_farm_module,zgil_theme)",
        default="zgil_theme",
    )
    active = fields.Boolean(string="Active", default=True)
    tenant_ids = fields.One2many("saas.tenant", "plan_id", string="Tenants")
