# -*- coding: utf-8 -*-
from odoo import api, fields, models


class PosConfig(models.Model):
    _inherit = "pos.config"

    branch_analytic_account_id = fields.Many2one(
        "account.analytic.account",
        string="Branch Analytic Account",
        help="Default branch analytic account propagated to POS order lines and session closing journal items.",
    )
    analytic_distribution = fields.Json(
        string="Branch Analytic Distribution",
        compute="_compute_analytic_distribution",
        store=True,
        readonly=False,
    )
    analytic_precision = fields.Integer(
        store=False,
        default=lambda self: self.env["decimal.precision"].precision_get("Percentage Analytic"),
    )
    zgil_variance_tolerance = fields.Float(
        string="Cash Variance Tolerance",
        default=0.0,
        help="Maximum absolute cash register difference allowed without a variance reason. "
             "Set to 0.0 to require a reason for any non-zero difference.",
    )
    zgil_max_cashier_discount_pct = fields.Float(
        string="Max Cashier Discount (%)",
        default=10.0,
        help="Maximum discount percentage a non-manager cashier may apply without Manager PIN override (POS-18).",
    )
    zgil_supervisor_variance_limit = fields.Float(
        string="Supervisor Cash Variance Limit",
        default=0.0,
        help="Absolute cash variance above this limit requires POS Manager approval before closing (0.0 = disabled) (POS-34).",
    )
    zgil_block_negative_stock = fields.Boolean(
        string="Block Online Negative Stock",
        default=False,
        help="When online, block selling storable products below qty_available (POS-40).",
    )
    zgil_block_expired_lots = fields.Boolean(
        string="Block Expired Lots",
        default=False,
        help="When online, block selling lots whose expiration date has passed (POS-42).",
    )

    def zgil_check_online_stock_and_lots(self, lines):
        """RPC helper for POS UI to validate online stock availability and lot expiry (POS-40, POS-42)."""
        self.ensure_one()
        if not lines:
            return {"ok": True}
        cfg_sudo = self.sudo()
        location = cfg_sudo.picking_type_id.warehouse_id.lot_stock_id if cfg_sudo.picking_type_id and cfg_sudo.picking_type_id.warehouse_id else False
        if self.zgil_block_negative_stock:
            qty_by_product = {}
            for line in lines:
                pid = line.get("product_id")
                qty = float(line.get("qty") or 0.0)
                if pid and qty > 0:
                    qty_by_product[pid] = qty_by_product.get(pid, 0.0) + qty
            if qty_by_product:
                products = self.env["product.product"].sudo().browse(list(qty_by_product.keys()))
                for prod in products:
                    if not prod.is_storable:
                        continue
                    avail = (prod.with_context(location=location.id).qty_available if location else prod.qty_available)
                    if avail < qty_by_product[prod.id]:
                        return {
                            "ok": False,
                            "reason": (
                                f"Insufficient stock for '{prod.display_name}': "
                                f"available {avail:.2f}, requested {qty_by_product[prod.id]:.2f} (POS-40)."
                            ),
                        }
        if self.zgil_block_expired_lots:
            now = fields.Datetime.now()
            Lot = self.env["stock.lot"].sudo()
            for line in lines:
                pid = line.get("product_id")
                lot_names = list(line.get("lot_names") or [])
                if line.get("lot_name") and line.get("lot_name") not in lot_names:
                    lot_names.append(line.get("lot_name"))
                lots_to_check = Lot
                if line.get("lot_id"):
                    lots_to_check |= Lot.browse(line["lot_id"]).exists()
                for lname in lot_names:
                    if lname and pid:
                        lots_to_check |= Lot.search([
                            ("name", "=", lname),
                            ("product_id", "=", pid),
                            ("company_id", "in", [False, self.company_id.id]),
                        ], limit=1)
                for lot in lots_to_check:
                    exp = getattr(lot, "expiration_date", False)
                    if exp and exp < now:
                        return {
                            "ok": False,
                            "reason": f"Lot '{lot.name}' expired on {exp} and cannot be sold (POS-42).",
                        }
        return {"ok": True}

    @api.depends("branch_analytic_account_id")
    def _compute_analytic_distribution(self):
        for cfg in self:
            if cfg.branch_analytic_account_id:
                cfg.analytic_distribution = {str(cfg.branch_analytic_account_id.id): 100}
            elif not cfg.analytic_distribution:
                cfg.analytic_distribution = False
