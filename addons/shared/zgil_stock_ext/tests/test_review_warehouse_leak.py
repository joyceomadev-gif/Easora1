# -*- coding: utf-8 -*-
"""Review regression test (review/sprint-6).

INV-05: a user restricted to one warehouse must not be able to read stock moves
(or move lines) belonging to another warehouse. Expectation encoded here; the
suite is expected to FAIL until stock.move / stock.move.line rules are added.
"""
from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "zgil_stock_ext", "review")
class TestReviewWarehouseLeak(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.wh1 = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.company.id)], limit=1
        )
        cls.wh2 = cls.env["stock.warehouse"].create({
            "name": "Leak Warehouse 2",
            "code": "LKW2",
            "company_id": cls.company.id,
        })
        cls.product = cls.env["product.product"].create({
            "name": "Leak Test Product",
            "type": "consu",
            "is_storable": True,
        })
        cls.user_wh1 = cls.env["res.users"].create({
            "name": "WH1 Only User",
            "login": "review_wh1_only",
            "email": "review_wh1@zgil.test",
            "group_ids": [Command.set([cls.env.ref("stock.group_stock_user").id])],
            "allowed_warehouse_ids": [Command.set([cls.wh1.id])],
        })
        # Move created in wh2 by a warehouse-2 user, invisible to wh1 user
        cls.wh2_picking = cls.env["stock.picking"].create({
            "picking_type_id": cls.wh2.in_type_id.id,
            "location_id": cls.env.ref("stock.stock_location_suppliers").id,
            "location_dest_id": cls.wh2.lot_stock_id.id,
            "move_ids": [Command.create({
                "product_id": cls.product.id,
                "product_uom_qty": 5.0,
                "product_uom": cls.product.uom_id.id,
                "location_id": cls.env.ref("stock.stock_location_suppliers").id,
                "location_dest_id": cls.wh2.lot_stock_id.id,
            })],
        })
        cls.wh2_picking.action_confirm()

    def test_01_restricted_user_cannot_read_other_warehouse_moves(self):
        moves = self.env["stock.move"].with_user(self.user_wh1).search(
            [("picking_id", "=", self.wh2_picking.id)]
        )
        self.assertEqual(
            moves, self.env["stock.move"],
            "INV-05 leak: a WH1-only user can read stock.move records of another warehouse",
        )

    def test_02_restricted_user_cannot_read_other_warehouse_move_lines(self):
        lines = self.env["stock.move.line"].with_user(self.user_wh1).search(
            [("picking_id", "=", self.wh2_picking.id)]
        )
        self.assertEqual(
            lines, self.env["stock.move.line"],
            "INV-05 leak: a WH1-only user can read stock.move.line records of another warehouse",
        )
