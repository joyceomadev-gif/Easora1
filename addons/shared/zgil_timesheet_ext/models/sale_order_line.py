# -*- coding: utf-8 -*-
from odoo import models
from odoo.fields import Domain


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    def _timesheet_compute_delivered_quantity_domain(self):
        domain = super()._timesheet_compute_delivered_quantity_domain()
        return Domain.AND([domain, [("zgil_approval_state", "=", "approved")]])
