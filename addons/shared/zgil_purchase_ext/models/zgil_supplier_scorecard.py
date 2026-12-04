# -*- coding: utf-8 -*-
from odoo import fields, models, tools


class ZgilSupplierScorecard(models.Model):
    _name = "zgil.supplier.scorecard"
    _description = "Supplier Delivery & Price Scorecard (PRC-07)"
    _auto = False
    _order = "on_time_rate desc, partner_id"

    partner_id = fields.Many2one("res.partner", string="Supplier", readonly=True)
    company_id = fields.Many2one("res.company", string="Company", readonly=True)
    total_orders = fields.Integer(string="Confirmed POs", readonly=True)
    total_deliveries = fields.Integer(string="Completed Receipts", readonly=True)
    on_time_deliveries = fields.Integer(string="On-Time Receipts", readonly=True)
    on_time_rate = fields.Float(string="On-Time Delivery (%)", readonly=True)
    avg_price_variance_pct = fields.Float(string="Avg Price Variance (%)", readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(
            """
            CREATE OR REPLACE VIEW %s AS (
                WITH po_stats AS (
                    SELECT
                        po.partner_id,
                        po.company_id,
                        COUNT(DISTINCT po.id) AS total_orders
                    FROM purchase_order po
                    WHERE po.state IN ('purchase', 'done')
                    GROUP BY po.partner_id, po.company_id
                ),
                delivery_stats AS (
                    SELECT
                        po.partner_id,
                        po.company_id,
                        COUNT(DISTINCT sp.id) AS total_deliveries,
                        COUNT(DISTINCT CASE
                            WHEN sp.date_done <= COALESCE(po.date_planned, sp.scheduled_date, sp.date_done)
                            THEN sp.id
                        END) AS on_time_deliveries
                    FROM purchase_order po
                    JOIN purchase_order_line pol ON pol.order_id = po.id
                    JOIN stock_move sm ON sm.purchase_line_id = pol.id
                    JOIN stock_picking sp ON sp.id = sm.picking_id
                    WHERE po.state IN ('purchase', 'done')
                      AND sp.state = 'done'
                    GROUP BY po.partner_id, po.company_id
                ),
                price_stats AS (
                    SELECT
                        po.partner_id,
                        po.company_id,
                        AVG(
                            CASE WHEN pol.price_unit > 0
                                THEN ABS(aml.price_unit - pol.price_unit) / pol.price_unit * 100.0
                                ELSE 0.0
                            END
                        ) AS avg_price_variance_pct
                    FROM purchase_order po
                    JOIN purchase_order_line pol ON pol.order_id = po.id
                    JOIN account_move_line aml ON aml.purchase_line_id = pol.id
                    JOIN account_move am ON am.id = aml.move_id
                    WHERE am.state = 'posted'
                      AND am.move_type = 'in_invoice'
                      AND aml.display_type = 'product'
                    GROUP BY po.partner_id, po.company_id
                )
                SELECT
                    MIN(po.id) AS id,
                    ps.partner_id,
                    ps.company_id,
                    ps.total_orders,
                    COALESCE(ds.total_deliveries, 0) AS total_deliveries,
                    COALESCE(ds.on_time_deliveries, 0) AS on_time_deliveries,
                    CASE
                        WHEN COALESCE(ds.total_deliveries, 0) > 0
                        THEN ROUND((COALESCE(ds.on_time_deliveries, 0)::numeric * 100.0) / ds.total_deliveries, 2)
                        ELSE 0.0
                    END AS on_time_rate,
                    COALESCE(ROUND(prs.avg_price_variance_pct::numeric, 2), 0.0) AS avg_price_variance_pct
                FROM po_stats ps
                JOIN purchase_order po ON po.partner_id = ps.partner_id AND po.company_id = ps.company_id
                LEFT JOIN delivery_stats ds ON ds.partner_id = ps.partner_id AND ds.company_id = ps.company_id
                LEFT JOIN price_stats prs ON prs.partner_id = ps.partner_id AND prs.company_id = ps.company_id
                GROUP BY
                    ps.partner_id,
                    ps.company_id,
                    ps.total_orders,
                    ds.total_deliveries,
                    ds.on_time_deliveries,
                    prs.avg_price_variance_pct
            )
            """ % self._table
        )
