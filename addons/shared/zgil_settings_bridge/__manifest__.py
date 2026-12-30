# -*- coding: utf-8 -*-
{
    "name": "Easorar Settings Bridge",
    "version": "19.0.1.0.0",
    "category": "Technical/Configuration",
    "summary": "Replaces core Enterprise settings toggles with Easorar and LGPL-3 modules without modifying Odoo core",
    "license": "LGPL-3",
    "author": "Jetsoft",
    "depends": [
        "account",
        "stock",
        "purchase",
        "point_of_sale",
    ],
    "data": [
        "views/res_config_settings_views.xml",
    ],
    "installable": True,
    "auto_install": True,
    "application": False,
}
