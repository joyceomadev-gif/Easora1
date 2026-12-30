# -*- coding: utf-8 -*-
import uuid

from odoo import Command, fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "zgil_stock_ext")
class TestZgilStockExt(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.wh1 = cls.env["stock.warehouse"].search([("company_id", "=", cls.company.id)], limit=1)
        cls.wh2 = cls.env["stock.warehouse"].create({
            "name": "Branch Warehouse 2",
            "code": "BR2",
            "company_id": cls.company.id,
        })
        cls.loc_wh1 = cls.wh1.lot_stock_id
        cls.loc_wh1_b = cls.env["stock.location"].create({
            "name": "WH1 Shelf B",
            "usage": "internal",
            "location_id": cls.wh1.view_location_id.id,
        })
        cls.loc_transit = cls.env["stock.location"].create({
            "name": "Inter-Branch Transit",
            "usage": "transit",
            "location_id": cls.wh1.view_location_id.id,
        })

        cls.product = cls.env["product.product"].create({
            "name": "Stock Ext Test Item",
            "type": "consu",
            "is_storable": True,
            "list_price": 100.0,
            "available_in_pos": True,
        })

        cls.user_no_wh = cls.env["res.users"].create({
            "name": "No Warehouse User",
            "login": "zgil_no_wh",
            "email": "no_wh@zgil.test",
            "group_ids": [Command.set([cls.env.ref("stock.group_stock_user").id])],
        })
        cls.user_wh1 = cls.env["res.users"].create({
            "name": "WH1 User",
            "login": "zgil_wh1",
            "email": "wh1@zgil.test",
            "group_ids": [Command.set([cls.env.ref("stock.group_stock_user").id])],
            "allowed_warehouse_ids": [Command.set([cls.wh1.id])],
        })
        cls.client_admin = cls.env["res.users"].create({
            "name": "Client Admin",
            "login": "zgil_client_admin",
            "email": "cadmin@zgil.test",
            "group_ids": [Command.set([
                cls.env.ref("base.group_erp_manager").id,
                cls.env.ref("stock.group_stock_manager").id,
            ])],
        })

    def test_01_strict_warehouse_access_matrix(self):
        """INV-05: Empty allowed_warehouse_ids = 0 access; assigned = isolated; admin & sudo exempt."""
        # Empty allowed_warehouse_ids -> 0 warehouses, 0 picking types, 0 internal quants
        self.env["stock.quant"]._update_available_quantity(self.product, self.loc_wh1, 5.0)
        self.env["stock.quant"]._update_available_quantity(self.product, self.wh2.lot_stock_id, 5.0)

        self.assertEqual(self.env["stock.warehouse"].with_user(self.user_no_wh).search_count([]), 0)
        self.assertEqual(self.env["stock.picking.type"].with_user(self.user_no_wh).search_count([]), 0)
        self.assertEqual(
            self.env["stock.quant"].with_user(self.user_no_wh).search_count([("location_id.usage", "=", "internal")]),
            0,
        )

        # Assigned to wh1 -> sees only wh1, never wh2
        whs = self.env["stock.warehouse"].with_user(self.user_wh1).search([])
        self.assertEqual(whs, self.wh1)
        quants = self.env["stock.quant"].with_user(self.user_wh1).search([("location_id.usage", "=", "internal")])
        self.assertTrue(quants)
        self.assertTrue(all(q.location_id.warehouse_id == self.wh1 for q in quants))

        # Client admin (group_erp_manager) & sudo() see all warehouses
        admin_whs = self.env["stock.warehouse"].with_user(self.client_admin).search([])
        self.assertIn(self.wh1, admin_whs)
        self.assertIn(self.wh2, admin_whs)
        self.assertIn(self.wh2, self.env["stock.warehouse"].with_user(self.user_no_wh).sudo().search([]))

    def test_02_goods_in_transit_view_domain(self):
        """INV-18: Goods in Transit action filters to usage='transit' and quantity > 0."""
        self.env["stock.quant"]._update_available_quantity(self.product, self.loc_transit, 7.0)
        action = self.env.ref("zgil_stock_ext.action_zgil_goods_in_transit")
        domain = eval(action.domain)
        transit_quants = self.env["stock.quant"].search(domain)
        self.assertTrue(transit_quants.filtered(lambda q: q.location_id == self.loc_transit and q.quantity == 7.0))

    def test_03_internal_transfer_negative_stock_blocked(self):
        """INV-34: Internal -> internal transfer exceeding on-hand raises UserError."""
        picking = self.env["stock.picking"].create({
            "picking_type_id": self.wh1.int_type_id.id,
            "location_id": self.loc_wh1.id,
            "location_dest_id": self.loc_wh1_b.id,
            "move_ids": [Command.create({
                "product_id": self.product.id,
                "product_uom_qty": 10.0,
                "product_uom": self.product.uom_id.id,
                "location_id": self.loc_wh1.id,
                "location_dest_id": self.loc_wh1_b.id,
            })],
        })
        picking.action_confirm()
        for move in picking.move_ids:
            move.quantity = 10.0
            move.picked = True
        with self.assertRaises(UserError):
            picking.button_validate()

    def test_04_offline_pos_sync_negative_stock_exception_logged(self):
        """POS-40, Conflict C3: Offline POS sync does not crash _action_done(); logs exception."""
        self.company.point_of_sale_update_stock_quantities = "real"
        sales_j = self.env["account.journal"].search(
            [("company_id", "=", self.company.id), ("type", "=", "sale")], limit=1
        ) or self.env["account.journal"].create({
            "name": "POS Sales", "code": "SPOS", "type": "sale", "company_id": self.company.id,
        })
        cash_j = self.env["account.journal"].search(
            [("company_id", "=", self.company.id), ("type", "=", "cash")], limit=1
        ) or self.env["account.journal"].create({
            "name": "POS Cash", "code": "SCSH", "type": "cash", "company_id": self.company.id,
        })
        pm = self.env["pos.payment.method"].create({
            "name": "Cash", "is_cash_count": True, "journal_id": cash_j.id, "company_id": self.company.id,
        })
        cfg_vals = {
            "name": "Stock Ext POS",
            "company_id": self.company.id,
            "journal_id": sales_j.id,
            "picking_type_id": self.wh1.pos_type_id.id,
            "payment_method_ids": [Command.set([pm.id])],
        }
        if "zgil_block_negative_stock" in self.env["pos.config"]._fields:
            cfg_vals["zgil_block_negative_stock"] = False
        cfg = self.env["pos.config"].create(cfg_vals)
        session = self.env["pos.session"].create({"config_id": cfg.id})
        session.action_pos_session_open()

        uid_str = str(uuid.uuid4())
        self.env["pos.order"].with_context(zgil_offline_pos_sync=True).sync_from_ui([{
            "uuid": uid_str,
            "name": f"Offline {uid_str[:8]}",
            "session_id": session.id,
            "user_id": self.env.user.id,
            "date_order": fields.Datetime.to_string(fields.Datetime.now()),
            "amount_total": 300.0,
            "amount_paid": 300.0,
            "amount_tax": 0.0,
            "amount_return": 0.0,
            "state": "paid",
            "lines": [[0, 0, {
                "product_id": self.product.id,
                "qty": 3.0,
                "price_unit": 100.0,
                "price_subtotal": 300.0,
                "price_subtotal_incl": 300.0,
                "discount": 0.0,
            }]],
            "payment_ids": [[0, 0, {
                "payment_method_id": pm.id,
                "amount": 300.0,
                "payment_date": fields.Datetime.to_string(fields.Datetime.now()),
            }]],
        }])

        order = self.env["pos.order"].search([("uuid", "=", uid_str)])
        self.assertEqual(order.state, "paid")
        self.assertTrue(order.picking_ids)
        exc = self.env["zgil.negative.stock.exception"].search([
            ("picking_id", "in", order.picking_ids.ids),
            ("product_id", "=", self.product.id),
        ])
        self.assertEqual(len(exc), 1)
        self.assertEqual(exc.shortage_qty, 3.0)

        # M-5: Client-supplied zgil_offline_pos_sync=True on a regular outgoing picking must still be blocked
        picking = self.env["stock.picking"].create({
            "picking_type_id": self.wh1.out_type_id.id,
            "location_id": self.wh1.lot_stock_id.id,
            "location_dest_id": self.env.ref("stock.stock_location_customers").id,
            "move_ids": [Command.create({
                "product_id": self.product.id,
                "product_uom_qty": 1.0,
                "product_uom": self.product.uom_id.id,
                "location_id": self.wh1.lot_stock_id.id,
                "location_dest_id": self.env.ref("stock.stock_location_customers").id,
            })],
        })
        picking.action_confirm()
        for move in picking.move_ids:
            move.quantity = 1.0
            move.picked = True
        with self.assertRaises(UserError):
            picking.with_context(zgil_offline_pos_sync=True).button_validate()

    def test_05_pos_cashier_without_warehouse_opens_and_closes_session(self):
        """RR-B5/RR-M1: A POS cashier sees only their POS config's warehouse, never other warehouses."""
        cashier = self.env["res.users"].create({
            "name": "Cashier No WH",
            "login": "zgil_cashier_nowh",
            "email": "cashier_nowh@zgil.test",
            "group_ids": [Command.set([
                self.env.ref("base.group_user").id,
                self.env.ref("point_of_sale.group_pos_user").id,
            ])],
        })
        self.assertFalse(cashier.allowed_warehouse_ids)
        self.env["stock.quant"]._update_available_quantity(self.product, self.wh1.lot_stock_id, 5.0)
        self.env["stock.quant"]._update_available_quantity(self.product, self.wh2.lot_stock_id, 5.0)

        sales_j = self.env["account.journal"].search(
            [("company_id", "=", self.company.id), ("type", "=", "sale")], limit=1
        ) or self.env["account.journal"].create({
            "name": "POS Sales RR", "code": "PSRR", "type": "sale", "company_id": self.company.id,
        })
        cash_j = self.env["account.journal"].search(
            [("company_id", "=", self.company.id), ("type", "=", "cash")], limit=1
        ) or self.env["account.journal"].create({
            "name": "POS Cash RR", "code": "PCRR", "type": "cash", "company_id": self.company.id,
        })
        pm_cash = self.env["pos.payment.method"].create({
            "name": "RR Cash", "is_cash_count": True, "journal_id": cash_j.id, "company_id": self.company.id,
        })
        pos_cfg = self.env["pos.config"].create({
            "name": "RR Till",
            "company_id": self.company.id,
            "journal_id": sales_j.id,
            "picking_type_id": self.wh1.pos_type_id.id,
            "payment_method_ids": [Command.set([pm_cash.id])],
        })
        session = self.env["pos.session"].with_user(cashier).create({"config_id": pos_cfg.id})
        session.with_user(cashier).action_pos_session_open()
        # Cashier sees WH1 (POS config's warehouse) and NEVER WH2
        visible_whs = self.env["stock.warehouse"].with_user(cashier).search([])
        self.assertEqual(visible_whs, self.wh1)
        wh2_quants = self.env["stock.quant"].with_user(cashier).search([
            ("location_id", "=", self.wh2.lot_stock_id.id),
        ])
        self.assertFalse(wh2_quants)
        session.with_user(cashier).action_pos_session_closing_control()
        self.assertEqual(session.state, "closed")

    def test_06_inv20_transfer_discrepancy_reason_and_report(self):
        """INV-20: Transfer discrepancy reason & notes recorded on picking and visible in report."""
        picking = self.env["stock.picking"].create({
            "picking_type_id": self.wh1.int_type_id.id,
            "location_id": self.wh1.lot_stock_id.id,
            "location_dest_id": self.wh2.lot_stock_id.id,
            "zgil_discrepancy_reason": "short",
            "zgil_discrepancy_notes": "2 units missing on arrival",
        })
        self.assertEqual(picking.zgil_discrepancy_reason, "short")
        report_action = self.env.ref("zgil_stock_ext.action_zgil_transfer_discrepancy_report")
        matched = self.env["stock.picking"].search(eval(report_action.domain))
        self.assertIn(picking, matched)

    def test_07_inv26_suggest_surplus_source(self):
        """INV-26: Orderpoint suggests another warehouse in the same company with surplus stock."""
        self.env["stock.quant"]._update_available_quantity(self.product, self.wh2.lot_stock_id, 25.0)
        rule = self.env["stock.warehouse.orderpoint"].create({
            "product_id": self.product.id,
            "warehouse_id": self.wh1.id,
            "location_id": self.wh1.lot_stock_id.id,
            "product_min_qty": 5.0,
            "product_max_qty": 10.0,
        })
        res = rule.action_suggest_surplus_source()
        self.assertEqual(res[rule.id], self.wh2.id)
        self.assertEqual(rule.zgil_suggested_surplus_wh_id, self.wh2)

        action = rule.action_create_surplus_transfer()
        picking = self.env["stock.picking"].browse(action["res_id"])
        self.assertEqual(picking.location_id, self.wh2.lot_stock_id)
        self.assertEqual(picking.location_dest_id, self.wh1.lot_stock_id)
        self.assertEqual(sum(picking.move_ids.mapped("product_uom_qty")), 10.0)

    def test_08_location_capacity_block_and_warn(self):
        """F1: Location capacity blocks incoming move when enforce='block' and warns when 'warn'."""
        self.loc_wh1_b.write({
            "zgil_enforce_capacity": "block",
            "zgil_max_qty": 5.0,
        })
        self.env["stock.quant"]._update_available_quantity(self.product, self.loc_wh1, 10.0)
        picking = self.env["stock.picking"].create({
            "picking_type_id": self.wh1.int_type_id.id,
            "location_id": self.loc_wh1.id,
            "location_dest_id": self.loc_wh1_b.id,
            "move_ids": [Command.create({
                "product_id": self.product.id,
                "product_uom_qty": 6.0,
                "product_uom": self.product.uom_id.id,
                "location_id": self.loc_wh1.id,
                "location_dest_id": self.loc_wh1_b.id,
            })],
        })
        picking.action_confirm()
        for move in picking.move_ids:
            move.quantity = 6.0
            move.picked = True
        with self.assertRaises(UserError):
            picking.button_validate()

        self.loc_wh1_b.zgil_enforce_capacity = "warn"
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        self.assertEqual(self.loc_wh1_b.zgil_current_qty, 6.0)

    def test_09_barcode_lookup_and_transfer_rpc(self):
        """F2 & F6: Barcode lookup resolves location/product and barcode transfer enforces warehouse access."""
        self.loc_wh1_b.barcode = "LOC-WH1-B"
        self.product.barcode = "PRD-TEST-001"
        self.env["stock.quant"]._update_available_quantity(self.product, self.loc_wh1, 8.0)

        loc_res = self.env["stock.picking"].zgil_barcode_lookup("LOC-WH1-B")
        self.assertEqual(loc_res["type"], "location")
        self.assertEqual(loc_res["data"]["id"], self.loc_wh1_b.id)

        prod_res = self.env["stock.picking"].zgil_barcode_lookup("PRD-TEST-001")
        self.assertEqual(prod_res["type"], "product")
        self.assertEqual(prod_res["data"]["id"], self.product.id)

        created = self.env["stock.picking"].zgil_barcode_create_internal_transfer(
            self.loc_wh1.id,
            self.loc_wh1_b.id,
            [{"product_id": self.product.id, "qty": 3.0}],
        )
        self.assertEqual(created["lines"][0]["quantity"], 3.0)
        res = self.env["stock.picking"].browse(created["id"]).zgil_barcode_validate()
        self.assertEqual(res["data"]["state"], "done")

    def test_10_quarantine_hold_and_release(self):
        """Quarantine hold moves stock into quarantine location and releases it back cleanly."""
        q_loc = self.env["stock.location"].create({
            "name": "WH1 Quarantine",
            "usage": "internal",
            "location_id": self.wh1.view_location_id.id,
            "zgil_is_quarantine": True,
        })
        self.env["stock.quant"]._update_available_quantity(self.product, self.loc_wh1, 10.0)
        hold = self.env["zgil.quarantine.record"].create({
            "warehouse_id": self.wh1.id,
            "product_id": self.product.id,
            "quantity": 4.0,
            "source_location_id": self.loc_wh1.id,
            "quarantine_location_id": q_loc.id,
            "release_location_id": self.loc_wh1.id,
            "reason": "damaged",
        })
        hold.action_move_to_quarantine()
        self.assertEqual(hold.state, "quarantined")
        self.assertEqual(self.product.with_context(location=q_loc.id).qty_available, 4.0)

        hold.action_release()
        self.assertEqual(hold.state, "released")
        self.assertEqual(self.product.with_context(location=q_loc.id).qty_available, 0.0)

    def test_11_cycle_count_blind_and_apply(self):
        """Cycle count generates lines, records counted qty, and applies inventory adjustment."""
        self.env["stock.quant"]._update_available_quantity(self.product, self.loc_wh1, 12.0)
        cc = self.env["zgil.cycle.count"].create({
            "warehouse_id": self.wh1.id,
            "location_id": self.loc_wh1.id,
            "blind_count": True,
        })
        cc.action_start()
        self.assertEqual(cc.state, "in_progress")
        line = cc.line_ids.filtered(lambda l: l.product_id == self.product)
        self.assertTrue(line)
        line.write({"counted_qty": 9.0, "is_counted": True})
        cc.action_submit()
        self.assertEqual(cc.state, "submitted")
        self.assertEqual(line.diff_qty, -3.0)
        cc.action_apply_adjustments()
        self.assertEqual(cc.state, "done")
        self.assertEqual(self.product.with_context(location=self.loc_wh1.id).qty_available, 9.0)
