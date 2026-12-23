# -*- coding: utf-8 -*-
{
    "name": "Easorar Theme De-branding Extensions",
    "version": "19.0.1.0.0",
    "category": "Themes/Backend",
    "summary": "De-brands optional core modules (auth_signup, digest, point_of_sale) when installed alongside Easorar Theme",
    "author": "Jetsoft",
    "license": "LGPL-3",
    "depends": ["zgil_theme", "auth_signup", "digest", "point_of_sale"],
    "data": [
        "views/auth_signup_templates.xml",
        "views/digest_templates.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "zgil_theme_debrand/static/src/xml/pos_lna_checklist.xml",
        ],
    },
    "installable": True,
    "application": False,
    "auto_install": True,
}
