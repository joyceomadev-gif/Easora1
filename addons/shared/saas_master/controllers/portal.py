# -*- coding: utf-8 -*-
from odoo import http, _
from odoo.http import request
from odoo.addons.portal.controllers.portal import CustomerPortal

class SaasCustomerPortal(CustomerPortal):

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        partner = request.env.user.partner_id
        if "tenant_count" in counters:
            values["tenant_count"] = request.env["saas.tenant"].search_count([
                ("partner_id", "=", partner.id),
                ("state", "!=", "deleted"),
            ])
        return values

    @http.route(["/my/instances", "/my/instances/page/<int:page>"], type="http", auth="user", website=True)
    def portal_my_instances(self, page=1, **kw):
        partner = request.env.user.partner_id
        tenants = request.env["saas.tenant"].search([
            ("partner_id", "=", partner.id),
            ("state", "!=", "deleted"),
        ], order="create_date desc")

        base_domain = request.env["ir.config_parameter"].sudo().get_param("saas.base_domain", "localhost")
        values = self._prepare_portal_layout_values()
        values.update({
            "tenants": tenants,
            "page_name": "instances",
            "default_url": "/my/instances",
            "base_domain": base_domain,
        })
        return request.render("saas_master.portal_my_instances_template", values)

    @http.route("/my/instances/<int:tenant_id>", type="http", auth="user", website=True)
    def portal_my_instance_detail(self, tenant_id, **kw):
        partner = request.env.user.partner_id
        tenant = request.env["saas.tenant"].search([
            ("id", "=", tenant_id),
            ("partner_id", "=", partner.id),
            ("state", "!=", "deleted"),
        ], limit=1)

        if not tenant:
            return request.redirect("/my/instances")

        base_domain = request.env["ir.config_parameter"].sudo().get_param("saas.base_domain", "localhost")
        invoices = tenant.contract_id.invoice_ids.sorted(
            key=lambda inv: inv.invoice_date or inv.create_date.date(),
            reverse=True
        ) if tenant.contract_id else []

        values = self._prepare_portal_layout_values()
        values.update({
            "tenant": tenant,
            "contract": tenant.contract_id,
            "invoices": invoices,
            "base_domain": base_domain,
            "page_name": "instance_detail",
        })
        return request.render("saas_master.portal_my_instance_detail_template", values)

    @http.route("/my/instances/<int:tenant_id>/sso", type="http", auth="user", website=True)
    def portal_my_instance_sso(self, tenant_id, **kw):
        partner = request.env.user.partner_id
        tenant = request.env["saas.tenant"].search([
            ("id", "=", tenant_id),
            ("partner_id", "=", partner.id),
            ("state", "=", "running"),
        ], limit=1)

        if not tenant:
            return request.redirect("/my/instances")

        # Fix Point 8: Enforce least-privilege SSO handoff using authenticated portal user's identity
        user_login = request.env.user.login or request.env.user.email
        sso_login = user_login if user_login else tenant.admin_login
        sso_action = tenant.sudo().action_login_sso(login=sso_login)
        url = sso_action.get("url") if isinstance(sso_action, dict) else False
        if url:
            return request.redirect(url, local=False)
        return request.redirect("/my/instances")
