# -*- coding: utf-8 -*-
import re
from odoo import models, fields, api, exceptions, _


class SaasModuleCatalog(models.Model):
    _name = "saas.module.catalog"
    _description = "SaaS Plan Module Catalog"
    _order = "category, name"

    name = fields.Char(string="Module Name", required=True)
    technical_name = fields.Char(string="Technical Name", required=True, index=True)
    category = fields.Selection(
        [
            ("core", "Core / Theme"),
            ("sales", "Sales & CRM"),
            ("pos", "Point of Sale"),
            ("inventory", "Inventory & Manufacturing"),
            ("accounting", "Accounting & Finance"),
            ("hr", "HR & Operations"),
            ("industry", "Industry / Custom"),
        ],
        string="Category",
        default="core",
    )
    active = fields.Boolean(default=True)
    notes = fields.Char(string="Notes")

    @api.constrains("technical_name")
    def _check_technical_name(self):
        for rec in self:
            if not re.match(r"^[a-z0-9_]+$", rec.technical_name or ""):
                raise exceptions.ValidationError(
                    _("Technical name '%s' must contain only lowercase letters, digits, and underscores.")
                    % rec.technical_name
                )
            dup = self.search([("id", "!=", rec.id), ("technical_name", "=", rec.technical_name)], limit=1)
            if dup:
                raise exceptions.ValidationError(_("Module '%s' already exists in the catalog.") % rec.technical_name)


class SaasTemplate(models.Model):
    _name = "saas.template"
    _description = "SaaS Database Template"
    _order = "db_name"

    name = fields.Char(string="Template Label", required=True)
    db_name = fields.Char(string="Database Name", required=True, index=True)
    version = fields.Char(string="Template Version", default="19.0.1", required=True)
    active = fields.Boolean(default=True)

    @api.constrains("db_name")
    def _check_db_name(self):
        for rec in self:
            if not re.match(r"^easorar_template_[a-z0-9_]+$", rec.db_name or ""):
                raise exceptions.ValidationError(
                    _("Template database name '%s' must start with 'easorar_template_'.") % rec.db_name
                )
            dup = self.search([("id", "!=", rec.id), ("db_name", "=", rec.db_name)], limit=1)
            if dup:
                raise exceptions.ValidationError(_("Template '%s' already exists.") % rec.db_name)

    @api.model
    def action_sync_from_servers(self):
        """Discovers available easorar_template_* databases from active SaaS host servers."""
        servers = self.env["saas.server"].search([("active", "=", True)])
        synced = 0
        for server in servers:
            if not server.agent_url:
                continue
            res = server._send_agent_request("GET", "/templates", timeout=15)
            if res.status_code == 200:
                for tmpl in res.json().get("templates", []):
                    db_name = tmpl.get("db_name")
                    if not db_name:
                        continue
                    existing = self.search([("db_name", "=", db_name)], limit=1)
                    if not existing:
                        label = db_name.replace("easorar_template_", "").replace("_", " ").title()
                        self.create({
                            "name": label,
                            "db_name": db_name,
                            "version": tmpl.get("version", "19.0.1"),
                        })
                        synced += 1
        return synced
