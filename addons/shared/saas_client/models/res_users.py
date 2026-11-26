# -*- coding: utf-8 -*-
from odoo import models, api, fields, exceptions, _


class ResUsers(models.Model):
    _inherit = "res.users"

    is_easorar_support = fields.Boolean(
        string="Easorar Support User",
        default=False,
        copy=False,
        groups="saas_client.group_easorar_support",
        help="Platform-managed support account excluded from tenant user quotas and restricted to Master SSO.",
    )

    def _is_support_operator(self):
        return self.env.su or self.env.user.has_group("saas_client.group_easorar_support")

    def _is_protected_system_account(self, user):
        """Returns True if user is __system__ (uid=1), public/default user, Easorar Support, or in group_system/support."""
        if user.id == 1 or user.sudo().is_easorar_support:
            return True
        for xmlid in ("base.public_user", "base.default_user", "base.user_root"):
            ref_u = self.env.ref(xmlid, raise_if_not_found=False)
            if ref_u and user.id == ref_u.id:
                return True
        if user.sudo().has_group("base.group_system") or user.sudo().has_group("saas_client.group_easorar_support"):
            return True
        return False

    def _protected_group_ids(self):
        ids = set()
        for xmlid in ("base.group_system", "saas_client.group_easorar_support"):
            grp = self.env.ref(xmlid, raise_if_not_found=False)
            if grp:
                ids.add(grp.id)
        return ids

    def _extract_group_ids_from_commands(self, commands):
        """Returns group IDs added or removed by x2many commands on group_ids."""
        touched = set()
        for cmd in commands or []:
            if not isinstance(cmd, (list, tuple)) or not cmd:
                continue
            op = cmd[0]
            if op in (3, 4) and len(cmd) >= 2:
                touched.add(cmd[1])
            elif op == 6 and len(cmd) >= 3 and isinstance(cmd[2], (list, tuple)):
                touched.update(cmd[2])
            elif op == 5:
                touched.update(self._protected_group_ids())
        return touched

    def _check_credentials(self, credential, env):
        # Block password / API-key / token credential checks for Easorar Support accounts
        if self.sudo().is_easorar_support:
            raise exceptions.AccessDenied(
                _("Easorar Support accounts can only authenticate via Master SSO.")
            )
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

    @api.constrains("group_ids", "active")
    def _check_at_least_one_administrator(self):
        if not self.env.registry._init_modules:
            return
        grp_erp = self.env.ref("base.group_erp_manager", raise_if_not_found=False)
        grp_sys = self.env.ref("base.group_system", raise_if_not_found=False)
        group_ids = [g.id for g in (grp_erp, grp_sys) if g]
        if group_ids:
            real_admins = self.sudo().search_count([
                ("active", "=", True),
                ("share", "=", False),
                ("is_easorar_support", "=", False),
                ("all_group_ids", "in", group_ids),
            ])
            if real_admins == 0:
                raise exceptions.ValidationError(_("You must have at least one active client administrator user."))

    def action_reset_password(self):
        if any(u.sudo().is_easorar_support for u in self):
            raise exceptions.AccessDenied(
                _("Password reset is disabled for Easorar Support accounts.")
            )
        return super().action_reset_password()

    def reset_password(self, login):
        user = self.sudo().with_context(active_test=False).search([("login", "=", login)], limit=1)
        if user and user.is_easorar_support:
            raise exceptions.AccessDenied(
                _("Password reset is disabled for Easorar Support accounts.")
            )
        return super().reset_password(login)

    @api.model_create_multi
    def create(self, vals_list):
        if not self._is_support_operator():
            protected = self._protected_group_ids()
            for vals in vals_list:
                if vals.get("is_easorar_support"):
                    raise exceptions.AccessDenied(
                        _("Security Violation: Only Easorar Support can create support accounts.")
                    )
                for field_name in ("group_ids", "groups_id"):
                    if field_name in vals:
                        touched = self._extract_group_ids_from_commands(vals[field_name])
                        if touched & protected:
                            raise exceptions.AccessDenied(
                                _("Security Violation: You cannot assign system or support administration groups.")
                            )

        config = self.env["saas.client.config"].sudo().get_config()
        if config and config.max_internal_users > 0:
            self.env.cr.execute("SELECT id FROM saas_client_config WHERE id = %s FOR UPDATE;", (config.id,))
            current_users = self.sudo().search_count([
                ("share", "=", False),
                ("active", "=", True),
                ("is_easorar_support", "=", False),
            ])
            new_internal_users = sum(
                1 for vals in vals_list
                if not vals.get("share", False)
                and vals.get("active", True)
                and not vals.get("is_easorar_support", False)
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
        if not self._is_support_operator():
            if any(self._is_protected_system_account(u) for u in self):
                raise exceptions.AccessDenied(
                    _("Security Violation: System, public, default, and support accounts cannot be modified.")
                )
            if "is_easorar_support" in vals:
                raise exceptions.AccessDenied(
                    _("Security Violation: Only Easorar Support can modify support account flags.")
                )
            protected = self._protected_group_ids()
            for field_name in ("group_ids", "groups_id"):
                if field_name in vals:
                    # For op 6 (replace), also check if protected groups are being added or removed
                    cmds = vals[field_name]
                    touched = self._extract_group_ids_from_commands(cmds)
                    if touched & protected:
                        raise exceptions.AccessDenied(
                            _("Security Violation: You cannot modify system or support administration groups.")
                        )
                    for cmd in cmds or []:
                        if isinstance(cmd, (list, tuple)) and cmd and cmd[0] == 6:
                            existing_protected = set(self.sudo().mapped("group_ids").ids) & protected
                            if existing_protected:
                                raise exceptions.AccessDenied(
                                    _("Security Violation: You cannot modify system or support administration groups.")
                                )

        # Block 2FA / API key / non-empty password changes on Easorar Support accounts
        if any(u.sudo().is_easorar_support for u in self):
            if vals.get("password") or vals.get("totp_secret") or vals.get("api_key_ids"):
                raise exceptions.AccessDenied(
                    _("Password, 2FA, and API key authentication are disabled for Easorar Support accounts.")
                )

        if "active" in vals and vals["active"]:
            config = self.env["saas.client.config"].sudo().get_config()
            if config and config.max_internal_users > 0:
                self.env.cr.execute("SELECT id FROM saas_client_config WHERE id = %s FOR UPDATE;", (config.id,))
                for user in self:
                    if not user.share and not user.active and not user.is_easorar_support:
                        current_users = self.sudo().search_count([
                            ("share", "=", False),
                            ("active", "=", True),
                            ("is_easorar_support", "=", False),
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

    def unlink(self):
        if not self._is_support_operator():
            if any(self._is_protected_system_account(u) for u in self):
                raise exceptions.AccessDenied(
                    _("Security Violation: System, public, default, and support accounts cannot be deleted.")
                )
        return super().unlink()


class ResGroups(models.Model):
    _inherit = "res.groups"

    def _is_support_operator(self):
        return self.env.su or self.env.user.has_group("saas_client.group_easorar_support")

    def _protected_group_ids(self):
        ids = set()
        for xmlid in ("base.group_system", "saas_client.group_easorar_support"):
            grp = self.env.ref(xmlid, raise_if_not_found=False)
            if grp:
                ids.add(grp.id)
        return ids

    @api.model_create_multi
    def create(self, vals_list):
        if not self._is_support_operator():
            raise exceptions.AccessDenied(
                _("Security Violation: Creating security groups is restricted to Easorar Support.")
            )
        return super().create(vals_list)

    def write(self, vals):
        if not self._is_support_operator():
            protected = self._protected_group_ids()
            if set(self.ids) & protected:
                raise exceptions.AccessDenied(
                    _("Security Violation: Modifying system or support security groups is restricted to Easorar Support.")
                )
            disallowed_fields = {"name", "privilege_id", "category_id"}
            if disallowed_fields & set(vals.keys()):
                raise exceptions.AccessDenied(
                    _("Security Violation: Modifying group definitions is restricted to Easorar Support.")
                )
            if "implied_ids" in vals:
                for cmd in vals.get("implied_ids") or []:
                    if not isinstance(cmd, (list, tuple)) or not cmd:
                        continue
                    op = cmd[0]
                    if op == 5:
                        raise exceptions.AccessDenied(
                            _("Security Violation: Clearing group implied_ids is restricted to Easorar Support.")
                        )
                    if op in (3, 4) and len(cmd) >= 2 and cmd[1] in protected:
                        raise exceptions.AccessDenied(
                            _("Security Violation: Linking system or support groups is restricted to Easorar Support.")
                        )
                    if op == 6 and len(cmd) >= 3 and (set(cmd[2]) & protected):
                        raise exceptions.AccessDenied(
                            _("Security Violation: Linking system or support groups is restricted to Easorar Support.")
                        )
            # Run with sudo() so internal _update_user_groups_view() can update base.user_groups_view
            # without granting erp_manager direct ir.ui.view write ACLs.
            return super(ResGroups, self.sudo()).write(vals)
        return super().write(vals)

    def unlink(self):
        if not self._is_support_operator():
            raise exceptions.AccessDenied(
                _("Security Violation: Deleting security groups is restricted to Easorar Support.")
            )
        return super().unlink()


class ResUsersApiKeys(models.Model):
    _inherit = "res.users.apikeys"

    def _generate(self, scope, name, expiration_date=None):
        if self.env.user.sudo().is_easorar_support:
            raise exceptions.AccessDenied(
                _("API keys are disabled for Easorar Support accounts.")
            )
        return super()._generate(scope, name, expiration_date=expiration_date)
