# -*- coding: utf-8 -*-
import re
from odoo import models, fields, api, exceptions, _

_TECH_NAME_RE = re.compile(r"^[a-z0-9_]+$")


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
    template_id = fields.Many2one("saas.template", string="Database Template")
    template_db = fields.Char(string="Template DB Name", default="easorar_template_retail")
    memory_limit = fields.Selection(
        [
            ("512m", "512 MiB (Retail Core 1-2 Tills)"),
            ("768m", "768 MiB (Retail Core 3+ Tills)"),
            ("1024m", "1024 MiB (Finance / Warehouse / Service)"),
            ("1g", "1 GiB (Legacy Alias)"),
        ],
        string="Container RAM Limit",
        default="512m",
        required=True,
    )
    cpu_limit = fields.Float(string="Container CPU Limit (vCPU)", default=0.5, required=True)
    module_catalog_ids = fields.Many2many(
        "saas.module.catalog",
        "saas_plan_module_catalog_rel",
        "plan_id",
        "module_id",
        string="Default Modules",
    )
    module_names = fields.Char(
        string="Bundled Modules",
        help="Comma-separated module technical names (auto-synced from Default Modules when selected)",
        default="zgil_theme",
    )
    active = fields.Boolean(string="Active", default=True)
    tenant_ids = fields.One2many("saas.tenant", "plan_id", string="Tenants")

    @api.onchange("template_id")
    def _onchange_template_id(self):
        if self.template_id:
            self.template_db = self.template_id.db_name

    @api.onchange("module_catalog_ids")
    def _onchange_module_catalog_ids(self):
        if self.module_catalog_ids:
            self.module_names = ",".join(self.module_catalog_ids.mapped("technical_name"))

    def get_effective_module_list(self):
        self.ensure_one()
        mods = [m.strip() for m in (self.module_names or "").split(",") if m.strip()]
        if mods:
            return mods
        if self.module_catalog_ids:
            return self.module_catalog_ids.mapped("technical_name")
        return []

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("template_id") and not vals.get("template_db"):
                tmpl = self.env["saas.template"].browse(vals["template_id"])
                if tmpl.exists():
                    vals["template_db"] = tmpl.db_name
        records = super().create(vals_list)
        for rec, vals in zip(records, vals_list):
            if rec.module_catalog_ids and not vals.get("module_names"):
                rec.module_names = ",".join(rec.module_catalog_ids.mapped("technical_name"))
        return records

    def write(self, vals):
        if vals.get("template_id"):
            tmpl = self.env["saas.template"].browse(vals["template_id"])
            if tmpl.exists():
                vals["template_db"] = tmpl.db_name
        res = super().write(vals)
        if "module_catalog_ids" in vals and "module_names" not in vals:
            for rec in self:
                rec.module_names = ",".join(rec.module_catalog_ids.mapped("technical_name"))
        return res

    def _find_unknown_modules(self):
        self.ensure_one()
        mods = self.get_effective_module_list()
        if not mods:
            return []
        known = set(self.env["ir.module.module"].sudo().search([("name", "in", mods)]).mapped("name"))
        return [m for m in mods if m not in known]

    @api.constrains("module_names")
    def _check_module_names(self):
        for rec in self:
            mods = rec.get_effective_module_list()
            invalid_fmt = [m for m in mods if not _TECH_NAME_RE.match(m)]
            if invalid_fmt:
                raise exceptions.ValidationError(
                    _("Invalid module technical name(s): %s. Use lowercase comma-separated technical names.")
                    % ", ".join(invalid_fmt)
                )
            unknown = rec._find_unknown_modules()
            if unknown:
                raise exceptions.ValidationError(
                    _("Unknown module(s) in Bundled Modules: %s. Please verify the technical names.")
                    % ", ".join(unknown)
                )

    def action_validate_modules(self):
        self.ensure_one()
        unknown = self._find_unknown_modules()
        if unknown:
            raise exceptions.UserError(
                _("Unknown module(s): %s") % ", ".join(unknown)
            )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Modules Validated"),
                "message": _("All %d bundled module(s) exist in the addon catalog.") % len(self.get_effective_module_list()),
                "type": "success",
                "sticky": False,
            },
        }
