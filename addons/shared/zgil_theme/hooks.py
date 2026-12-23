# -*- coding: utf-8 -*-
import base64
import logging
import os
from odoo import tools

_logger = logging.getLogger(__name__)


def post_init_hook(env):
    """Set ZGIL Home as the landing page for internal users, configure EasorarBot branding, and refresh menu cache."""
    action = env.ref("zgil_theme.action_zgil_home", raise_if_not_found=False)
    if action:
        # Default for newly created users
        env["ir.default"].set("res.users", "action_id", action.id)
        # Set for existing internal users (share=False)
        internal_users = env["res.users"].with_context(active_test=False).search([("share", "=", False)])
        if internal_users:
            internal_users.sudo().write({"action_id": action.id})

    # Configure EasorarBot (replace OdooBot branding)
    try:
        partner_root = env.ref("base.partner_root", raise_if_not_found=False)
        user_root = env.ref("base.user_root", raise_if_not_found=False)

        image_path = os.path.join(os.path.dirname(__file__), "static", "src", "img", "zgil-192.png")
        image_data = None
        if os.path.exists(image_path):
            with open(image_path, "rb") as f:
                image_data = base64.b64encode(f.read())

        if partner_root:
            vals = {"name": "EasorarBot", "email": "easorarbot@easorar.com"}
            if image_data:
                vals["image_1920"] = image_data
            partner_root.sudo().write(vals)

        if user_root:
            user_root.sudo().write({"name": "EasorarBot", "email": "easorarbot@easorar.com"})

        # Update channels with OdooBot in name
        if "discuss.channel" in env:
            channels = env["discuss.channel"].sudo().search([("name", "ilike", "OdooBot")])
            for ch in channels:
                ch.write({"name": ch.name.replace("OdooBot", "EasorarBot")})

        # Update bot onboarding messages strictly authored by the root bot partner
        if "mail.message" in env and partner_root:
            msgs = env["mail.message"].sudo().search([
                ("author_id", "=", partner_root.id),
                ("body", "ilike", "Odoo"),
            ])
            for msg in msgs:
                if "Odoo's" in msg.body or "OdooBot" in msg.body:
                    new_body = (
                        str(msg.body)
                        .replace("Odoo's", "Easorar's")
                        .replace("OdooBot", "EasorarBot")
                        .replace("Odoo", "Easorar")
                    )
                    msg.write({"body": new_body})
    except Exception as e:
        _logger.warning("Could not customize EasorarBot: %s", e)

    # Update default company logos to Easorar logo
    try:
        logo_path = os.path.join(os.path.dirname(__file__), "static", "src", "img", "easorar_logo.png")
        if os.path.exists(logo_path):
            with open(logo_path, "rb") as f:
                easorar_logo_b64 = base64.b64encode(f.read())
            companies = env["res.company"].sudo().search([])
            for comp in companies:
                if comp.uses_default_logo or not comp.logo:
                    comp.partner_id.sudo().write({"image_1920": easorar_logo_b64})
                    comp.sudo().write({"uses_default_logo": True})
            env["res.company"].sudo()._apply_default_email_colors()
    except Exception as e:
        _logger.warning("Could not set default Easorar company logo: %s", e)

    # Set PWA / web app name branding if unset or still defaulting to Odoo
    try:
        icp = env["ir.config_parameter"].sudo()
        current_app_name = icp.get_param("web.web_app_name")
        if not current_app_name or current_app_name.strip().lower() == "odoo":
            icp.set_param("web.web_app_name", "Easorar")
    except Exception as e:
        _logger.warning("Could not set web.web_app_name: %s", e)

    # Scrub Odoo branding from standalone mail.template records (subject & body_html)
    try:
        import re
        if "mail.template" in env:
            templates = env["mail.template"].sudo().with_context(active_test=False).search([
                "|", ("subject", "ilike", "Odoo"), ("body_html", "ilike", "Odoo"),
            ])
            phrase_replacements = [
                ("Powered by Odoo", "Powered by Jetsoft"),
                ("OdooBot", "EasorarBot"),
                ("Odoo's", "Easorar's"),
                ("invites you to connect to Odoo", "invites you to connect to Easorar"),
                ("Welcome to Odoo", "Welcome to Easorar"),
                ("Your Odoo domain is:", "Your Easorar domain is:"),
                ("http://yourcompany.odoo.com", "https://easorar.com"),
                ("Never heard of Odoo?", "Never heard of Easorar?"),
                ("Odoo Tour", "Easorar Tour"),
                ("Enjoy Odoo!", "Enjoy Easorar!"),
                ("Your Odoo Periodic Digest", "Your Easorar Periodic Digest"),
                ("a calculator in Odoo", "a calculator in Easorar"),
                ("Odoo Mobile", "Easorar Mobile"),
                ("Your Odoo ", "Your Easorar "),
                ("Odoo account", "Easorar account"),
                ("Odoo instance", "Easorar instance"),
                ("on Odoo", "on Easorar"),
                ("in Odoo", "in Easorar"),
                ('alt="Odoo"', 'alt="Easorar"'),
                ("/web/static/img/logo_inverse_white_206px.png", "/zgil_theme/static/src/img/easorar_logo.png"),
                ('t-attf-href="/odoo/', 't-attf-href="/easorar/'),
            ]
            for tmpl in templates:
                updates = {}
                if tmpl.subject and "Odoo" in tmpl.subject:
                    new_subj = tmpl.subject
                    for old, new in phrase_replacements:
                        new_subj = new_subj.replace(old, new)
                    if new_subj != tmpl.subject:
                        updates["subject"] = new_subj
                if tmpl.body_html and ("Odoo" in str(tmpl.body_html) or "odoo.com" in str(tmpl.body_html)):
                    new_body = str(tmpl.body_html)
                    new_body = re.sub(
                        r'href="https?://(?:www\.)?odoo\.com[^"]*"',
                        'href="https://jetsoft.com"',
                        new_body,
                        flags=re.IGNORECASE,
                    )
                    new_body = re.sub(r'>\s*Odoo\s*</a>', '>Jetsoft</a>', new_body)
                    for old, new in phrase_replacements:
                        new_body = new_body.replace(old, new)
                    if new_body != str(tmpl.body_html):
                        updates["body_html"] = new_body
                if updates:
                    tmpl.write(updates)
    except Exception as e:
        _logger.warning("Could not scrub mail.template Odoo branding: %s", e)

    # Clear menu cache
    try:
        env.registry.clear_cache()
    except Exception as e:
        _logger.warning("Could not clear cache in post_init_hook: %s", e)


def uninstall_hook(env):
    """Reset menu cache upon uninstallation to restore default Odoo icons."""
    try:
        env.registry.clear_cache()
    except Exception as e:
        _logger.warning("Could not clear cache in uninstall_hook: %s", e)
