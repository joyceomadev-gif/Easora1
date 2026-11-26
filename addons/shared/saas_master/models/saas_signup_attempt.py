# -*- coding: utf-8 -*-
from odoo import models, fields

class SaasSignupAttempt(models.Model):
    _name = "saas.signup.attempt"
    _description = "SaaS Signup Rate Limit Attempt"
    _rec_name = "ip"

    ip = fields.Char(string="Client IP", required=True, index=True)
    attempt_time = fields.Datetime(string="Attempt Time", default=fields.Datetime.now, index=True)
