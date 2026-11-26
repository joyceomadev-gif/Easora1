# -*- coding: utf-8 -*-
from odoo import models, exceptions, _


class IrModuleModule(models.Model):
    _inherit = "ir.module.module"

    def _check_easorar_support_access(self):
        """Allow module mutations only for superuser (CLI/internal) or Easorar Support."""
        if self.env.su or self.env.user.has_group("saas_client.group_easorar_support"):
            return
        raise exceptions.AccessDenied(
            _("Security Lockout: Module management is restricted to Easorar Support.")
        )

    def button_immediate_install(self):
        self._check_easorar_support_access()
        return super().button_immediate_install()

    def button_install(self):
        self._check_easorar_support_access()
        return super().button_install()

    def button_immediate_upgrade(self):
        self._check_easorar_support_access()
        return super().button_immediate_upgrade()

    def button_upgrade(self):
        self._check_easorar_support_access()
        return super().button_upgrade()

    def update_list(self):
        self._check_easorar_support_access()
        return super().update_list()

    def button_immediate_uninstall(self):
        self._check_easorar_support_access()
        for module in self:
            if module.name in ("saas_client", "zgil_theme"):
                raise exceptions.UserError(
                    _("System Protection: SaaS core module '%s' cannot be uninstalled.") % module.shortdesc
                )
        return super().button_immediate_uninstall()

    def button_uninstall(self):
        self._check_easorar_support_access()
        for module in self:
            if module.name in ("saas_client", "zgil_theme"):
                raise exceptions.UserError(
                    _("System Protection: SaaS core module '%s' cannot be uninstalled.") % module.shortdesc
                )
        return super().button_uninstall()

    def create(self, vals_list):
        self._check_easorar_support_access()
        return super().create(vals_list)

    def write(self, vals):
        self._check_easorar_support_access()
        if vals.get("state") in ("uninstalled", "to remove", "to upgrade"):
            for module in self:
                if module.name in ("saas_client", "zgil_theme"):
                    raise exceptions.UserError(
                        _("System Protection: SaaS core module '%s' cannot be uninstalled or removed.") % module.shortdesc
                    )
        return super().write(vals)

    def unlink(self):
        self._check_easorar_support_access()
        for module in self:
            if module.name in ("saas_client", "zgil_theme"):
                raise exceptions.UserError(
                    _("System Protection: SaaS core module '%s' cannot be removed.") % module.shortdesc
                )
        return super().unlink()


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    def _install_modules(self, modules):
        """Block module_* toggles in Settings for non-support users (runs before .sudo())."""
        if modules and not (self.env.su or self.env.user.has_group("saas_client.group_easorar_support")):
            raise exceptions.AccessDenied(
                _("Security Lockout: Installing apps from Settings is restricted to Easorar Support.")
            )
        return super()._install_modules(modules)

    def execute(self):
        if not (self.env.su or self.env.user.has_group("saas_client.group_easorar_support")):
            if self.env.user.has_group("base.group_erp_manager"):
                # Block any uninstalled module_* toggle before running standard Settings with sudo()
                to_install = [
                    fname[len("module_"):]
                    for fname in self._fields
                    if fname.startswith("module_") and getattr(self, fname)
                ]
                if to_install:
                    uninstalled = self.env["ir.module.module"].sudo().search_count([
                        ("name", "in", to_install),
                        ("state", "!=", "installed"),
                    ])
                    if uninstalled:
                        raise exceptions.AccessDenied(
                            _("Security Lockout: Installing apps from Settings is restricted to Easorar Support.")
                        )
                return super(ResConfigSettings, self.sudo()).execute()
        return super().execute()
