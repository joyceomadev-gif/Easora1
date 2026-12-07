# -*- coding: utf-8 -*-
from odoo import api, fields, models


class CrmLead(models.Model):
    _inherit = "crm.lead"

    zgil_budget_confirmed = fields.Boolean(string="Budget Confirmed (BANT)")
    zgil_authority = fields.Char(string="Decision Authority (BANT)")
    zgil_need = fields.Text(string="Business Need (BANT)")
    zgil_timeline = fields.Char(string="Target Timeline (BANT)")
    zgil_bant_score = fields.Integer(
        string="BANT Score",
        compute="_compute_zgil_bant_score",
        store=True,
    )

    @api.depends("zgil_budget_confirmed", "zgil_authority", "zgil_need", "zgil_timeline")
    def _compute_zgil_bant_score(self):
        for lead in self:
            score = 0
            if lead.zgil_budget_confirmed:
                score += 1
            if (lead.zgil_authority or "").strip():
                score += 1
            if (lead.zgil_need or "").strip():
                score += 1
            if (lead.zgil_timeline or "").strip():
                score += 1
            lead.zgil_bant_score = score


class ResUsers(models.Model):
    _inherit = "res.users"

    zgil_sales_target = fields.Float(
        string="Individual Sales Target",
        default=0.0,
        help="Individual revenue target for CRM salesperson tracking (CRM-41/43).",
    )
