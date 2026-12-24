# -*- coding: utf-8 -*-
from odoo import models, fields, api, exceptions, _
import logging

_logger = logging.getLogger(__name__)


class SaasClientConfig(models.Model):
    _name = "saas.client.config"
    _description = "SaaS Client Configuration and Subscription State"

    name = fields.Char(string="Tenant Name", default="Tenant Configuration")
    tenant_id = fields.Char(string="Tenant ID", index=True)
    subdomain = fields.Char(string="Subdomain")
    master_url = fields.Char(string="Master Platform URL")
    secret_token = fields.Char(string="Shared SSO Secret Token", groups="base.group_system", copy=False)
    max_internal_users = fields.Integer(string="Maximum Internal Users", default=5)
    status = fields.Selection(
        [
            ("running", "Running"),
            ("suspended", "Suspended"),
            ("expired", "Expired"),
        ],
        string="Tenant Status",
        default="running",
        required=True,
    )
    expiry_date = fields.Date(string="Plan Expiry Date")

    def write(self, vals):
        if not self.env.su:
            raise exceptions.AccessDenied(_("Security Violation: SaaS Configuration cannot be modified directly."))
        return super().write(vals)

    def unlink(self):
        if not self.env.su:
            raise exceptions.AccessDenied(_("Security Violation: SaaS Configuration cannot be deleted."))
        return super().unlink()

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and self.search_count([]) > 0:
            raise exceptions.AccessDenied(_("Security Violation: SaaS Configuration cannot be created directly."))
        return super().create(vals_list)

    # Allowlisted Settings menus (excluding Apps and module-install menus like website.menu_website_add_features)
    SETTINGS_MENUS_FOR_ERP_MANAGER = (
        "base_setup.menu_config",
        "account.menu_account_config",
        "sale.menu_sale_general_settings",
        "purchase.menu_purchase_general_settings",
        "stock.menu_stock_general_settings",
        "point_of_sale.menu_pos_global_settings",
        "crm.crm_config_settings_menu",
        "project.project_config_settings_menu_action",
        "hr_timesheet.hr_timesheet_menu_configuration",
        "hr.hr_menu_configuration",
        "hr_expense.menu_hr_expense_global_settings",
        "hr_recruitment.menu_hr_recruitment_global_settings",
        "mrp.menu_mrp_config",
        "calendar.menu_calendar_settings",
        "event.menu_event_global_settings",
        "fleet.fleet_config_settings_menu",
        "maintenance.menu_maintenance_config",
        "mass_mailing.menu_mass_mailing_global_settings",
        "website.menu_website_global_configuration",
        "website.menu_website_website_settings",
        "website_slides.website_slides_menu_config_settings",
    )

    @api.model
    def _register_hook(self):
        super()._register_hook()
        try:
            with self.env.cr.savepoint():
                self.env.cr.execute("SELECT pg_advisory_xact_lock(918273645);")
                self._ensure_easorar_support_user()
                self._enforce_erp_manager_hardening()
                self._expose_module_settings_menus()
        except Exception as err:
            _logger.warning("SaaS Client _register_hook skipped/deferred: %s", err)

    @api.model
    def get_config(self):
        config = self.search([], limit=1)
        if not config:
            _logger.critical("Security violation: saas_client_config record is missing. Failing closed.")
            config = self.sudo().create({
                "name": "Tampered SaaS Config",
                "max_internal_users": 0,
                "status": "suspended",
            })
        return config

    # App manager groups assigned to Easorar Support when those apps are installed,
    # so support@easorar.com can open Settings / app views without ACL denials (e.g. POS models).
    SUPPORT_APP_MANAGER_GROUPS = (
        "account.group_account_manager",
        "sales_team.group_sale_manager",
        "purchase.group_purchase_manager",
        "stock.group_stock_manager",
        "point_of_sale.group_pos_manager",
        "hr.group_hr_manager",
        "project.group_project_manager",
        "hr_timesheet.group_timesheet_manager",
        "mrp.group_mrp_manager",
        "website.group_website_designer",
    )

    @api.model
    def _ensure_easorar_support_user(self):
        """Creates or updates the hidden SSO-only Easorar Support account on install/upgrade."""
        support_group = self.env.ref("saas_client.group_easorar_support", raise_if_not_found=False)
        if not support_group:
            return
        group_ids = [support_group.id]
        for xmlid in self.SUPPORT_APP_MANAGER_GROUPS:
            grp = self.env.ref(xmlid, raise_if_not_found=False)
            if grp:
                group_ids.append(grp.id)
        group_cmds = [(4, gid) for gid in group_ids]
        Users = self.env["res.users"].sudo().with_context(active_test=False, no_reset_password=True)
        support_user = Users.search([("login", "=", "support@easorar.com")], limit=1)
        if not support_user:
            support_user = Users.create({
                "name": "Easorar Support",
                "login": "support@easorar.com",
                "email": "support@easorar.com",
                "is_easorar_support": True,
                "active": True,
                "group_ids": group_cmds,
            })
        else:
            missing_cmds = [(4, gid) for gid in group_ids if gid not in support_user.group_ids.ids]
            vals = {
                "is_easorar_support": True,
                "active": True,
            }
            if missing_cmds:
                vals["group_ids"] = missing_cmds
            if support_user.password:
                vals["password"] = False
            support_user.write(vals)

    @api.model
    def _enforce_erp_manager_hardening(self):
        """Tightens base.group_erp_manager ACLs and locks ir.module.module to read-only for non-support users."""
        erp_group = self.env.ref("base.group_erp_manager", raise_if_not_found=False)
        if not erp_group:
            return

        restricted_models = [
            "ir.rule",
            "ir.model.access",
            "ir.model",
            "ir.model.constraint",
            "ir.model.data",
            "ir.model.fields",
            "ir.model.fields.selection",
            "ir.model.relation",
            "res.groups.privilege",
            "reset.view.arch.wizard",
            "ir.module.module",
        ]
        acls = self.env["ir.model.access"].sudo().search([
            ("group_id", "=", erp_group.id),
            ("model_id.model", "in", restricted_models),
        ])
        if acls:
            acls.write({
                "perm_write": False,
                "perm_create": False,
                "perm_unlink": False,
            })

        # Keep perm_write=True on res.groups so erp_manager can assign non-protected groups
        # (ResGroups.write() blocks protected groups and structural fields), while blocking create/unlink.
        group_acls = self.env["ir.model.access"].sudo().search([
            ("group_id", "=", erp_group.id),
            ("model_id.model", "=", "res.groups"),
        ])
        if group_acls:
            group_acls.write({
                "perm_write": True,
                "perm_create": False,
                "perm_unlink": False,
            })

        # Ensure ir.module.module has no write/create/unlink ACLs for any group other than group_system/support
        module_acls = self.env["ir.model.access"].sudo().search([
            ("model_id.model", "=", "ir.module.module"),
            ("group_id", "!=", self.env.ref("base.group_system").id),
            ("group_id", "!=", self.env.ref("saas_client.group_easorar_support").id),
        ])
        if module_acls:
            module_acls.write({
                "perm_write": False,
                "perm_create": False,
                "perm_unlink": False,
            })

        # Hide base_import_module menu if installed
        import_menu = self.env.ref("base_import_module.menu_view_base_module_import", raise_if_not_found=False)
        support_group = self.env.ref("saas_client.group_easorar_support", raise_if_not_found=False)
        if import_menu and support_group:
            import_menu.sudo().write({"group_ids": [(6, 0, [support_group.id])]})

    # Optional models referenced by module Settings / Payment configuration that only grant
    # base.group_system in core Odoo ACLs (model_name, read, write, create, unlink).
    SETTINGS_MODEL_ACLS_FOR_ERP_MANAGER = (
        ("ir.actions.act_window", True, False, False, False),
        ("ir.actions.act_window.view", True, False, False, False),
        ("payment.provider", True, True, True, True),
        ("payment.method", True, True, True, True),
        ("payment.token", True, False, False, False),
        ("payment.transaction", True, True, True, False),
        ("decimal.precision", True, True, False, False),
    )

    @api.model
    def _expose_module_settings_menus(self):
        """Grants base.group_erp_manager visibility to allowlisted module Settings menus and ACLs.

        Module installation and Apps menus remain restricted to Easorar Support via
        ResConfigSettings.execute() / _install_modules() and IrModuleModule overrides.
        """
        erp_group = self.env.ref("base.group_erp_manager", raise_if_not_found=False)
        if not erp_group:
            return
        for xmlid in self.SETTINGS_MENUS_FOR_ERP_MANAGER:
            menu = self.env.ref(xmlid, raise_if_not_found=False)
            if menu and erp_group not in menu.sudo().group_ids:
                menu.sudo().write({"group_ids": [(4, erp_group.id)]})

        IrModel = self.env["ir.model"].sudo()
        IrModelAccess = self.env["ir.model.access"].sudo()
        for model_name, p_read, p_write, p_create, p_unlink in self.SETTINGS_MODEL_ACLS_FOR_ERP_MANAGER:
            model = IrModel.search([("model", "=", model_name)], limit=1)
            if not model:
                continue
            acl_name = f"saas_client.{model_name}.erp_manager"
            acl = IrModelAccess.search([
                ("model_id", "=", model.id),
                ("group_id", "=", erp_group.id),
            ], limit=1)
            vals = {
                "perm_read": p_read,
                "perm_write": p_write,
                "perm_create": p_create,
                "perm_unlink": p_unlink,
            }
            if acl:
                if any(getattr(acl, k) != v for k, v in vals.items()):
                    acl.write(vals)
            else:
                IrModelAccess.create({
                    "name": acl_name,
                    "model_id": model.id,
                    "group_id": erp_group.id,
                    **vals,
                })

    @api.model
    def _cron_report_telemetry(self):
        """Reports active users and storage usage back to saas_master"""
        config = self.get_config()
        if not config.master_url or not config.secret_token:
            return

        user_count = self.env["res.users"].sudo().search_count([
            ("share", "=", False),
            ("active", "=", True),
            ("is_easorar_support", "=", False),
        ])
        _logger.info("SaaS Client Telemetry: Tenant %s has %s active internal users", config.tenant_id, user_count)
