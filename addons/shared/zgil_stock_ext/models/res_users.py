# -*- coding: utf-8 -*-
from odoo import fields, models


class ResUsers(models.Model):
    _inherit = "res.users"

    allowed_warehouse_ids = fields.Many2many(
        "stock.warehouse",
        "zgil_res_users_warehouse_rel",
        "user_id",
        "warehouse_id",
        string="Allowed Warehouses",
        help="Strict warehouse access (INV-05): non-admin users with an empty list have zero warehouse access.",
    )
    zgil_effective_warehouse_ids = fields.Many2many(
        "stock.warehouse",
        compute="_compute_zgil_effective_warehouse_ids",
        string="Effective POS/Stock Warehouses",
    )

    def _compute_zgil_effective_warehouse_ids(self):
        PosConfig = self.env["pos.config"].sudo()
        PosSession = self.env["pos.session"].sudo()
        for user in self:
            whs = user.allowed_warehouse_ids
            sessions = PosSession.search([
                ("user_id", "=", user.id),
                ("state", "in", ("opening_control", "opened", "closing_control")),
            ])
            whs |= sessions.mapped("config_id.picking_type_id.warehouse_id")
            configs = PosConfig.search([
                "|",
                ("basic_employee_ids.user_id", "=", user.id),
                ("advanced_employee_ids.user_id", "=", user.id),
            ])
            whs |= configs.mapped("picking_type_id.warehouse_id")
            user.zgil_effective_warehouse_ids = whs
