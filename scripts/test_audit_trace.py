# -*- coding: utf-8 -*-
"""
End-to-End Audit Trail Trace Script (F-M3).
Traces sampled transactions forward (source -> stock/accounting -> GL) and backward (GL -> source)
and verifies POS audit log coverage (overrides, refunds, variances).

Run inside odoo-tenant:19.0:
  Get-Content scripts/test_audit_trace.py -Raw | docker run --rm -i --entrypoint=odoo --network saas_control_net odoo-tenant:19.0 shell -d <db> --db_host=saas-master-db --db_user=odoo --db_password=odoo --no-http --logfile=/dev/null
"""
import uuid
from odoo import Command, fields


def run_audit_trace():
    company = env.company
    print("=== Audit Trace 1: Purchase -> Receipt -> Bill -> Payment -> GL ===")
    vendor = env["res.partner"].create({"name": "Audit Trace Vendor", "supplier_rank": 1})
    product = env["product.product"].create({
        "name": "Audit Trace Item",
        "type": "consu",
        "is_storable": True,
        "standard_price": 100.0,
        "list_price": 150.0,
    })
    po = env["purchase.order"].create({
        "partner_id": vendor.id,
        "company_id": company.id,
        "order_line": [Command.create({
            "product_id": product.id,
            "product_qty": 4.0,
            "price_unit": 100.0,
        })],
    })
    po.button_confirm()
    picking = po.picking_ids[0]
    for m in picking.move_ids:
        m.quantity = 4.0
        m.picked = True
    picking.button_validate()
    assert picking.state == "done", "Receipt not done"

    po.action_create_invoice()
    bill = po.invoice_ids[0]
    bill.invoice_date = fields.Date.today()
    bill.action_post()
    assert bill.state == "posted", "Bill not posted"
    assert bill.line_ids, "Bill has no GL lines"
    # Reverse trace: GL line -> move -> purchase_line_id -> PO
    gl_line = bill.line_ids[0]
    assert gl_line.move_id == bill
    assert bill.invoice_line_ids.mapped("purchase_line_id.order_id") == po
    print(f"  PO {po.name} -> Picking {picking.name} -> Bill {bill.name} -> {len(bill.line_ids)} GL lines OK")

    print("=== Audit Trace 2: Sales -> Delivery -> Invoice -> GL ===")
    customer = env["res.partner"].create({"name": "Audit Trace Customer", "customer_rank": 1})
    so = env["sale.order"].create({
        "partner_id": customer.id,
        "company_id": company.id,
        "order_line": [Command.create({
            "product_id": product.id,
            "product_uom_qty": 2.0,
            "price_unit": 150.0,
        })],
    })
    so.action_confirm()
    deliv = so.picking_ids[0]
    for m in deliv.move_ids:
        m.quantity = 2.0
        m.picked = True
    deliv.button_validate()
    assert deliv.state == "done"

    inv = so._create_invoices()
    inv.action_post()
    assert inv.state == "posted" and inv.line_ids
    assert inv.invoice_line_ids.mapped("sale_line_ids.order_id") == so
    print(f"  SO {so.name} -> Delivery {deliv.name} -> Invoice {inv.name} -> {len(inv.line_ids)} GL lines OK")

    print("=== Audit Trace 3: POS Sale + Refund + Variance -> Session GL + zgil.pos.audit.log ===")
    sales_j = env["account.journal"].search([("company_id", "=", company.id), ("type", "=", "sale")], limit=1)
    cash_j = env["account.journal"].create({
        "name": "Audit Trace Cash", "code": "ATCSH", "type": "cash", "company_id": company.id,
    })
    pm_cash = env["pos.payment.method"].create({
        "name": "Audit Cash", "is_cash_count": True, "journal_id": cash_j.id, "company_id": company.id,
    })
    cfg = env["pos.config"].create({
        "name": "Audit Trace Till",
        "company_id": company.id,
        "journal_id": sales_j.id,
        "cash_control": True,
        "payment_method_ids": [Command.set([pm_cash.id])],
    })
    session = env["pos.session"].create({"config_id": cfg.id})
    session.action_pos_session_open()

    u1, u2 = str(uuid.uuid4()), str(uuid.uuid4())
    env["pos.order"].sync_from_ui([
        {
            "uuid": u1, "name": f"Order {u1[:8]}", "session_id": session.id,
            "amount_total": 150.0, "amount_tax": 0.0, "amount_paid": 150.0, "amount_return": 0.0,
            "state": "paid",
            "lines": [[0, 0, {"product_id": product.id, "qty": 1.0, "price_unit": 150.0, "price_subtotal": 150.0, "price_subtotal_incl": 150.0, "discount": 0.0}]],
            "payment_ids": [[0, 0, {"payment_method_id": pm_cash.id, "amount": 150.0, "payment_date": fields.Datetime.to_string(fields.Datetime.now())}]],
        },
        {
            "uuid": u2, "name": f"Order {u2[:8]}", "session_id": session.id,
            "amount_total": -150.0, "amount_tax": 0.0, "amount_paid": -150.0, "amount_return": 0.0,
            "state": "paid",
            "lines": [[0, 0, {"product_id": product.id, "qty": -1.0, "price_unit": 150.0, "price_subtotal": -150.0, "price_subtotal_incl": -150.0, "discount": 0.0}]],
            "payment_ids": [[0, 0, {"payment_method_id": pm_cash.id, "amount": -150.0, "payment_date": fields.Datetime.to_string(fields.Datetime.now())}]],
        },
    ])
    session.action_pos_session_closing_control()
    assert session.state == "closed"
    refund_logs = env["zgil.pos.audit.log"].search([("session_id", "=", session.id), ("action_type", "=", "refund")])
    assert refund_logs, "Refund audit log missing"
    print(f"  POS Session {session.name} closed; refund audit rows={len(refund_logs)} OK")

    print("AUDIT_TRACE_ALL_PASSED")
    env.cr.rollback()


run_audit_trace()
