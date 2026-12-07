# -*- coding: utf-8 -*-
from odoo import fields, models, tools


class ZgilPosDailySummary(models.Model):
    _name = "zgil.pos.daily.summary"
    _description = "POS Daily Sales Summary & Analysis"
    _auto = False
    _order = "sale_date desc, config_id"

    sale_date = fields.Date(string="Date", readonly=True)
    config_id = fields.Many2one("pos.config", string="Outlet / Terminal", readonly=True)
    user_id = fields.Many2one("res.users", string="Cashier User", readonly=True)
    employee_id = fields.Many2one("hr.employee", string="Cashier", readonly=True)
    payment_method_id = fields.Many2one("pos.payment.method", string="Payment Method", readonly=True)
    company_id = fields.Many2one("res.company", string="Company", readonly=True)
    order_count = fields.Integer(string="Orders", readonly=True)
    gross_sales = fields.Float(string="Gross Sales", readonly=True)
    discount_total = fields.Float(string="Discounts", readonly=True)
    refund_total = fields.Float(string="Refunds", readonly=True)
    net_sales = fields.Float(string="Net Sales", readonly=True)
    margin_total = fields.Float(string="Margin", readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(f"""
            CREATE OR REPLACE VIEW {self._table} AS (
                WITH line_agg AS (
                    SELECT
                        pol.order_id,
                        SUM(CASE WHEN pol.qty > 0 THEN pol.price_unit * pol.qty ELSE 0 END) AS gross_amt,
                        SUM(CASE WHEN pol.qty > 0 THEN (pol.price_unit * pol.qty) - pol.price_subtotal_incl ELSE 0 END) AS discount_amt,
                        SUM(CASE WHEN pol.qty < 0 THEN ABS(pol.price_subtotal_incl) ELSE 0 END) AS refund_amt,
                        SUM(pol.price_subtotal_incl) AS net_amt,
                        SUM(pol.price_subtotal - COALESCE(pol.total_cost, 0)) AS margin_amt
                    FROM pos_order_line pol
                    GROUP BY pol.order_id
                ),
                pay_agg AS (
                    SELECT
                        pp.pos_order_id AS order_id,
                        pp.payment_method_id,
                        SUM(pp.amount) AS pay_amt
                    FROM pos_payment pp
                    GROUP BY pp.pos_order_id, pp.payment_method_id
                ),
                order_pay_total AS (
                    SELECT
                        order_id,
                        NULLIF(SUM(pay_amt), 0) AS total_pay
                    FROM pay_agg
                    GROUP BY order_id
                )
                SELECT
                    ROW_NUMBER() OVER () AS id,
                    DATE(po.date_order) AS sale_date,
                    ps.config_id AS config_id,
                    po.user_id AS user_id,
                    po.employee_id AS employee_id,
                    pa.payment_method_id AS payment_method_id,
                    po.company_id AS company_id,
                    COUNT(DISTINCT po.id) AS order_count,
                    SUM(COALESCE(la.gross_amt, 0) * COALESCE(pa.pay_amt / opt.total_pay, 1.0)) AS gross_sales,
                    SUM(COALESCE(la.discount_amt, 0) * COALESCE(pa.pay_amt / opt.total_pay, 1.0)) AS discount_total,
                    SUM(COALESCE(la.refund_amt, 0) * COALESCE(pa.pay_amt / opt.total_pay, 1.0)) AS refund_total,
                    SUM(COALESCE(la.net_amt, 0) * COALESCE(pa.pay_amt / opt.total_pay, 1.0)) AS net_sales,
                    SUM(COALESCE(la.margin_amt, 0) * COALESCE(pa.pay_amt / opt.total_pay, 1.0)) AS margin_total
                FROM pos_order po
                JOIN pos_session ps ON ps.id = po.session_id
                LEFT JOIN line_agg la ON la.order_id = po.id
                LEFT JOIN pay_agg pa ON pa.order_id = po.id
                LEFT JOIN order_pay_total opt ON opt.order_id = po.id
                WHERE po.state IN ('paid', 'done', 'invoiced')
                GROUP BY
                    DATE(po.date_order),
                    ps.config_id,
                    po.user_id,
                    po.employee_id,
                    pa.payment_method_id,
                    po.company_id
            )
        """)
