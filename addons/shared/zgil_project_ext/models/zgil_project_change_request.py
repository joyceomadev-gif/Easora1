# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class ZgilProjectChangeRequest(models.Model):
    _name = "zgil.project.change.request"
    _description = "Project Change Request (PRJ-35)"
    _inherit = ["tier.validation", "mail.thread", "mail.activity.mixin"]
    _order = "create_date desc, id desc"

    _state_field = "state"
    _state_from = ["draft", "submitted"]
    _state_to = ["approved"]
    _tier_validation_manual_config = False

    name = fields.Char(string="Reference", required=True, copy=False, default="New")
    project_id = fields.Many2one("project.project", string="Project", required=True, ondelete="cascade")
    company_id = fields.Many2one(related="project_id.company_id", string="Company", store=True)
    requester_id = fields.Many2one("res.users", string="Requested By", default=lambda self: self.env.user)
    scope_impact = fields.Text(string="Scope Impact", required=True)
    budget_impact = fields.Float(string="Budget Impact", default=0.0)
    schedule_impact_days = fields.Integer(string="Schedule Impact (Days)", default=0)
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("submitted", "Submitted"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        string="Status",
        default="draft",
        tracking=True,
    )

    @api.model_create_multi
    def create(self, vals_list):
        seq = self.env["ir.sequence"]
        for vals in vals_list:
            if not vals.get("name") or vals.get("name") == "New":
                vals["name"] = seq.next_by_code("zgil.project.change.request") or "New"
        return super().create(vals_list)

    def action_submit(self):
        for rec in self:
            rec.state = "submitted"
            if rec.need_validation:
                rec.request_validation()
        return True

    def action_approve(self):
        for rec in self:
            if rec.need_validation or (rec.review_ids and rec.validation_status != "validated"):
                raise ValidationError(
                    _("Change Request '%s' requires tier approval before it can be approved (PRJ-35).") % rec.name
                )
            rec.state = "approved"
        return True

    def action_reject(self):
        self.write({"state": "rejected"})
        return True
