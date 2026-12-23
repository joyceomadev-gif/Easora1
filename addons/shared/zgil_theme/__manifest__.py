# -*- coding: utf-8 -*-
{
    "name": "Easorar Theme",
    "version": "19.0.1.0.0",
    "category": "Themes/Backend",
    "summary": "Easorar ERP by Jetsoft: refined branding, modern home screen, and vertical sidebar",
    "description": """
Easorar Theme
=============
Official theme and visual foundation for Easorar ERP by Jetsoft:
* Unified design tokens (teal brand #0F6B63, mint #E4F1EF, Inter typography, 10/14/16px radius).
* Branded login, database manager, and global favicon suite.
* Custom Easorar Home screen (zgil_home) landing page with auto-fill module card grid, real-time search, and 24px stroke icon system.
* Left vertical sidebar navigation with right-opening submenus and stacked systray.
    """,
    "author": "Jetsoft",
    "license": "LGPL-3",
    "depends": ["web", "mail", "mail_bot", "portal"],
    "data": [
        "data/ir_config_parameter.xml",
        "data/actions.xml",
        "views/layout_templates.xml",
        "views/login_templates.xml",
        "views/mail_templates.xml",
    ],
    "assets": {
        "web._assets_primary_variables": [
            ("prepend", "zgil_theme/static/src/scss/primary_variables.scss"),
        ],
        "web.assets_frontend": [
            "zgil_theme/static/src/scss/fonts.scss",
            "zgil_theme/static/src/scss/zgil_tokens.scss",
            "zgil_theme/static/src/scss/typography.scss",
            "zgil_theme/static/src/scss/login.scss",
            "zgil_theme/static/src/scss/portal.scss",
            "zgil_theme/static/src/js/favicon.js",
        ],
        "web.assets_backend": [
            "zgil_theme/static/src/scss/fonts.scss",
            "zgil_theme/static/src/scss/zgil_tokens.scss",
            "zgil_theme/static/src/scss/typography.scss",
            "zgil_theme/static/src/scss/zgil_home.scss",
            "zgil_theme/static/src/scss/sidebar.scss",
            "zgil_theme/static/src/scss/control_panel.scss",
            "zgil_theme/static/src/scss/search_panel.scss",
            "zgil_theme/static/src/scss/list_view.scss",
            "zgil_theme/static/src/scss/form_view.scss",
            "zgil_theme/static/src/scss/kanban_view.scss",
            "zgil_theme/static/src/scss/modal_dialogs.scss",
            "zgil_theme/static/src/js/icons.js",
            "zgil_theme/static/src/js/router_patch.js",
            "zgil_theme/static/src/js/navbar_patch.js",
            "zgil_theme/static/src/js/settings_patch.js",
            "zgil_theme/static/src/js/favicon.js",
            "zgil_theme/static/src/js/debrand.js",
            "zgil_theme/static/src/js/zgil_home.js",
            "zgil_theme/static/src/js/list_renderer.js",
            "zgil_theme/static/src/xml/navbar.xml",
            "zgil_theme/static/src/xml/zgil_home.xml",
            "zgil_theme/static/src/xml/settings_edition.xml",
            "zgil_theme/static/src/xml/install_scoped_app.xml",
        ],
        "point_of_sale._assets_pos": [
            "zgil_theme/static/src/scss/fonts.scss",
            "zgil_theme/static/src/scss/zgil_tokens.scss",
            "zgil_theme/static/src/scss/pos_theme.scss",
            "zgil_theme/static/src/js/favicon.js",
            "zgil_theme/static/src/js/pos_receipt_patch.js",
            "zgil_theme/static/src/xml/pos_receipt.xml",
        ],
    },
    "post_init_hook": "post_init_hook",
    "uninstall_hook": "uninstall_hook",
    "installable": True,
    "application": False,
    "auto_install": False,
}
