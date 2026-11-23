# -*- coding: utf-8 -*-
from odoo import models, api, fields, exceptions, _

class ResUsers(models.Model):
    _inherit = "res.users"

    def _check_credentials(self, credential, env):
        res = super()._check_credentials(credential, env)
        config = self.env["saas.client.config"].sudo().get_config()
        if config:
            if config.status and config.status != "running":
                raise exceptions.AccessDenied(
                    _("Instance Lockout: This instance is currently %s. Please reactivate via your customer portal.")
                    % config.status
                )
            if config.expiry_date:
                today = fields.Date.context_today(self)
                if config.expiry_date < today:
                    raise exceptions.AccessDenied(
                        _("Instance Lockout: Subscription for this instance has expired. Please renew via your customer portal.")
                    )
        return res

    @api.model_create_multi
    def create(self, vals_list):
        config = self.env["saas.client.config"].sudo().get_config()
        if config and config.max_internal_users > 0:
            # Fix M4: Acquire row-level lock to prevent concurrent user cap bypass
            try:
                self.env.cr.execute("SELECT id FROM saas_client_config WHERE id = %s FOR UPDATE NOWAIT;", (config.id,))
            except Exception:
                pass

            current_users = self.search_count([
                ("share", "=", False),
                ("active", "=", True),
            ])
            new_internal_users = sum(
                1 for vals in vals_list
                if not vals.get("share", False) and vals.get("active", True)
            )
            if current_users + new_internal_users > config.max_internal_users:
                raise exceptions.UserError(
                    _(
                        "User quota reached! Your SaaS plan allows a maximum of %s internal users. "
                        "Please upgrade your plan via the customer portal to add more team members."
                    )
                    % config.max_internal_users
                )
        return super().create(vals_list)

    def write(self, vals):
        if "active" in vals and vals["active"]:
            config = self.env["saas.client.config"].sudo().get_config()
            if config and config.max_internal_users > 0:
                try:
                    self.env.cr.execute("SELECT id FROM saas_client_config WHERE id = %s FOR UPDATE NOWAIT;", (config.id,))
                except Exception:
                    pass

                for user in self:
                    if not user.share and not user.active:
                        current_users = self.search_count([
                            ("share", "=", False),
                            ("active", "=", True),
                        ])
                        if current_users + 1 > config.max_internal_users:
                            raise exceptions.UserError(
                                _(
                                    "Cannot activate user! Your SaaS plan allows a maximum of %s internal users. "
                                    "Please upgrade your plan via the customer portal."
                                )
                                % config.max_internal_users
                            )
        return super().write(vals)
