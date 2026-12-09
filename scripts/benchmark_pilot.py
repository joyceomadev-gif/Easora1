#!/usr/bin/env python3
"""
Repeatable Retail Pilot Benchmark (F-M6)
Runs against a live PLAN-RETAIL tenant database via `odoo shell` and measures
POS checkout latency and session close time under Nigeria (l10n_ng) configuration.
"""
import time
import uuid
from odoo import fields, Command


def run_benchmark():
    t_start = time.perf_counter()
    company = env.company
    ng = env["res.country"].search([("code", "=", "NG")], limit=1)
    ngn = env["res.currency"].search([("name", "=", "NGN")], limit=1)
    if nng := ngn:
        nng.active = True
    if ng and company.country_id != ng:
        company.write({"country_id": ng.id, "currency_id": ngn.id if ngn else company.currency_id.id})

    wh = env["stock.warehouse"].search([("company_id", "=", company.id)], limit=1)
    sales_j = env["account.journal"].search([("company_id", "=", company.id), ("type", "=", "sale")], limit=1)
    cash_j = env["account.journal"].create({
        "name": "Pilot Bench Cash", "code": "PBCSH", "type": "cash", "company_id": company.id,
    })
    pm_cash = env["pos.payment.method"].create({
        "name": "Bench Cash", "is_cash_count": True, "journal_id": cash_j.id, "company_id": company.id,
    })
    cfg = env["pos.config"].create({
        "name": "Pilot Bench Till",
        "company_id": company.id,
        "journal_id": sales_j.id,
        "picking_type_id": wh.pos_type_id.id if wh else False,
        "payment_method_ids": [Command.set([pm_cash.id])],
    })

    prod = env["product.product"].create({
        "name": "Bench Storable Item",
        "type": "consu",
        "is_storable": True,
        "list_price": 1000.0,
        "available_in_pos": True,
    })
    if wh:
        env["stock.quant"]._update_available_quantity(prod, wh.lot_stock_id, 50.0)

    session = env["pos.session"].create({"config_id": cfg.id})
    session.action_pos_session_open()

    t_chk_0 = time.perf_counter()
    uid_str = str(uuid.uuid4())
    env["pos.order"].sync_from_ui([{
        "uuid": uid_str,
        "name": f"Bench {uid_str[:8]}",
        "session_id": session.id,
        "user_id": env.user.id,
        "date_order": fields.Datetime.to_string(fields.Datetime.now()),
        "amount_total": 1000.0,
        "amount_paid": 1000.0,
        "amount_tax": 0.0,
        "amount_return": 0.0,
        "state": "paid",
        "lines": [[0, 0, {
            "product_id": prod.id,
            "qty": 1.0,
            "price_unit": 1000.0,
            "price_subtotal": 1000.0,
            "price_subtotal_incl": 1000.0,
            "discount": 0.0,
        }]],
        "payment_ids": [[0, 0, {
            "amount": 1000.0,
            "payment_method_id": pm_cash.id,
            "payment_date": fields.Datetime.to_string(fields.Datetime.now()),
        }]],
    }])
    t_chk_1 = time.perf_counter()

    t_cls_0 = time.perf_counter()
    session.cash_register_balance_end_real = 1000.0
    session.action_pos_session_closing_control()
    t_cls_1 = time.perf_counter()

    checkout_ms = (t_chk_1 - t_chk_0) * 1000.0
    close_ms = (t_cls_1 - t_cls_0) * 1000.0
    total_ms = (t_cls_1 - t_start) * 1000.0
    print(f"PILOT_BENCHMARK: checkout_ms={checkout_ms:.1f} close_ms={close_ms:.1f} total_ms={total_ms:.1f}")


run_benchmark()
env.cr.rollback()
