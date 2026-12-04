# -*- coding: utf-8 -*-
from odoo import api, SUPERUSER_ID
from odoo.addons.zgil_stock_ext import post_init_seed_allowed_warehouses


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    post_init_seed_allowed_warehouses(env)
