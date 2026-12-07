# -*- coding: utf-8 -*-
from odoo import fields, models, tools


class ZgilStockAgeingReport(models.Model):
    _name = "zgil.stock.ageing.report"
    _description = "Stock Ageing Analysis (INV-35)"
    _auto = False
    _order = "age_days desc, product_id"

    product_id = fields.Many2one("product.product", string="Product", readonly=True)
    categ_id = fields.Many2one("product.category", string="Product Category", readonly=True)
    location_id = fields.Many2one("stock.location", string="Location", readonly=True)
    warehouse_id = fields.Many2one("stock.warehouse", string="Warehouse", readonly=True)
    lot_id = fields.Many2one("stock.lot", string="Lot/Serial", readonly=True)
    company_id = fields.Many2one("res.company", string="Company", readonly=True)
    in_date = fields.Datetime(string="Incoming Date", readonly=True)
    age_days = fields.Integer(string="Age (Days)", readonly=True)
    age_bucket = fields.Selection(
        [
            ("0_30", "0-30 Days"),
            ("31_60", "31-60 Days"),
            ("61_90", "61-90 Days"),
            ("90_plus", "90+ Days"),
        ],
        string="Age Bucket",
        readonly=True,
    )
    quantity = fields.Float(string="On Hand Qty", readonly=True)
    qty_0_30 = fields.Float(string="0-30 Days Qty", readonly=True)
    qty_31_60 = fields.Float(string="31-60 Days Qty", readonly=True)
    qty_61_90 = fields.Float(string="61-90 Days Qty", readonly=True)
    qty_90_plus = fields.Float(string="90+ Days Qty", readonly=True)
    stock_value = fields.Float(string="Estimated Value", readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(f"""
            CREATE OR REPLACE VIEW {self._table} AS (
                SELECT
                    sq.id AS id,
                    sq.product_id AS product_id,
                    pt.categ_id AS categ_id,
                    sq.location_id AS location_id,
                    sl.warehouse_id AS warehouse_id,
                    sq.lot_id AS lot_id,
                    sq.company_id AS company_id,
                    sq.in_date AS in_date,
                    GREATEST(0, FLOOR(EXTRACT(EPOCH FROM (NOW() AT TIME ZONE 'UTC' - COALESCE(sq.in_date, sq.create_date, NOW() AT TIME ZONE 'UTC'))) / 86400))::integer AS age_days,
                    CASE
                        WHEN EXTRACT(EPOCH FROM (NOW() AT TIME ZONE 'UTC' - COALESCE(sq.in_date, sq.create_date, NOW() AT TIME ZONE 'UTC'))) / 86400 <= 30 THEN '0_30'
                        WHEN EXTRACT(EPOCH FROM (NOW() AT TIME ZONE 'UTC' - COALESCE(sq.in_date, sq.create_date, NOW() AT TIME ZONE 'UTC'))) / 86400 <= 60 THEN '31_60'
                        WHEN EXTRACT(EPOCH FROM (NOW() AT TIME ZONE 'UTC' - COALESCE(sq.in_date, sq.create_date, NOW() AT TIME ZONE 'UTC'))) / 86400 <= 90 THEN '61_90'
                        ELSE '90_plus'
                    END AS age_bucket,
                    sq.quantity AS quantity,
                    CASE WHEN EXTRACT(EPOCH FROM (NOW() AT TIME ZONE 'UTC' - COALESCE(sq.in_date, sq.create_date, NOW() AT TIME ZONE 'UTC'))) / 86400 <= 30 THEN sq.quantity ELSE 0 END AS qty_0_30,
                    CASE WHEN EXTRACT(EPOCH FROM (NOW() AT TIME ZONE 'UTC' - COALESCE(sq.in_date, sq.create_date, NOW() AT TIME ZONE 'UTC'))) / 86400 > 30
                          AND EXTRACT(EPOCH FROM (NOW() AT TIME ZONE 'UTC' - COALESCE(sq.in_date, sq.create_date, NOW() AT TIME ZONE 'UTC'))) / 86400 <= 60 THEN sq.quantity ELSE 0 END AS qty_31_60,
                    CASE WHEN EXTRACT(EPOCH FROM (NOW() AT TIME ZONE 'UTC' - COALESCE(sq.in_date, sq.create_date, NOW() AT TIME ZONE 'UTC'))) / 86400 > 60
                          AND EXTRACT(EPOCH FROM (NOW() AT TIME ZONE 'UTC' - COALESCE(sq.in_date, sq.create_date, NOW() AT TIME ZONE 'UTC'))) / 86400 <= 90 THEN sq.quantity ELSE 0 END AS qty_61_90,
                    CASE WHEN EXTRACT(EPOCH FROM (NOW() AT TIME ZONE 'UTC' - COALESCE(sq.in_date, sq.create_date, NOW() AT TIME ZONE 'UTC'))) / 86400 > 90 THEN sq.quantity ELSE 0 END AS qty_90_plus,
                    sq.quantity * COALESCE((pp.standard_price ->> sq.company_id::text)::double precision, 0.0) AS stock_value
                FROM stock_quant sq
                JOIN stock_location sl ON sl.id = sq.location_id
                JOIN product_product pp ON pp.id = sq.product_id
                JOIN product_template pt ON pt.id = pp.product_tmpl_id
                WHERE sl.usage = 'internal'
                  AND sq.quantity > 0
            )
        """)
