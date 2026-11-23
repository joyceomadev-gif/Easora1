# -*- coding: utf-8 -*-
from odoo import models, exceptions, _

class IrModuleModule(models.Model):
    _inherit = "ir.module.module"

    def button_immediate_uninstall(self):
        for module in self:
            if module.name in ("saas_client", "zgil_theme"):
                raise exceptions.UserError(
                    _("System Protection: SaaS core module '%s' cannot be uninstalled.") % module.shortdesc
                )
        return super().button_immediate_uninstall()

    def button_uninstall(self):
        for module in self:
            if module.name in ("saas_client", "zgil_theme"):
                raise exceptions.UserError(
                    _("System Protection: SaaS core module '%s' cannot be uninstalled.") % module.shortdesc
                )
        return super().button_uninstall()

    def unlink(self):
        for module in self:
            if module.name in ("saas_client", "zgil_theme"):
                raise exceptions.UserError(
                    _("System Protection: SaaS core module '%s' cannot be removed.") % module.shortdesc
                )
        return super().unlink()
