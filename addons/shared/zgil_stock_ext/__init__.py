# -*- coding: utf-8 -*-
from . import models


def post_init_seed_allowed_warehouses(env):
    """RR-M1/RR-M6: Seed allowed_warehouse_ids for pre-existing stock users and managers."""
    group_ids = []
    for xmlid in ("stock.group_stock_user", "stock.group_stock_manager"):
        grp = env.ref(xmlid, raise_if_not_found=False)
        if grp:
            group_ids.append(grp.id)
    if not group_ids:
        return
    users = env["res.users"].sudo().search([
        ("share", "=", False),
        ("group_ids", "in", group_ids),
        ("allowed_warehouse_ids", "=", False),
    ])
    for user in users:
        whs = env["stock.warehouse"].sudo().search([("company_id", "in", user.company_ids.ids)])
        if whs:
            user.allowed_warehouse_ids = [(6, 0, whs.ids)]
