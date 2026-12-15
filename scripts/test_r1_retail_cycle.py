# -*- coding: utf-8 -*-
"""
Full End-to-End R1 Retail Cycle & Security/SoD Verification on l10n_ng.
Run inside odoo shell on a DB cloned from easorar_template_retail:
  Get-Content scripts/test_r1_retail_cycle.py -Raw | docker run --rm -i ... odoo-tenant:19.0 odoo shell -d <db> --no-http --logfile=
"""
import uuid
from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError


def run_r1_e2e(env):
    print("=== 1. Setup l10n_ng Company & SoD Users ===", flush=True)
    ng_country = env.ref("base.ng")
    ngn = env.ref("base.NGN")
    ngn.active = True

    company = env["res.company"].create({
        "name": "ZGIL R1 Nigeria Retail Ltd",
        "country_id": ng_country.id,
        "currency_id": ngn.id,
        "zgil_three_way_match_mode": "payment_hold",
    })
    env.user.write({"company_ids": [Command.link(company.id)], "company_id": company.id})
    env = env(context=dict(env.context, allowed_company_ids=[company.id]))
    env["account.chart.template"].with_company(company).try_loading("ng", company=company, install_demo=False)

    # Ensure journals & accounts
    Journal = env["account.journal"].with_company(company)
    exp_acc = env["account.account"].with_company(company).search([
        ("company_ids", "in", company.id), ("account_type", "=", "expense")
    ], limit=1)
    inc_acc = env["account.account"].with_company(company).search([
        ("company_ids", "in", company.id), ("account_type", "=", "income")
    ], limit=1)
    cogs_acc = env["account.account"].with_company(company).search([
        ("company_ids", "in", company.id), ("account_type", "=", "expense_direct_cost")
    ], limit=1) or exp_acc
    stock_val_acc = env["account.account"].with_company(company).create({
        "name": "R1 Stock Valuation",
        "code": "140800",
        "account_type": "asset_current",
        "company_ids": [Command.link(company.id)],
    })
    stock_in_acc = env["account.account"].with_company(company).create({
        "name": "R1 Stock Input",
        "code": "140810",
        "account_type": "asset_current",
        "reconcile": True,
        "company_ids": [Command.link(company.id)],
    })
    purchase_j = Journal.search([("company_id", "=", company.id), ("type", "=", "purchase")], limit=1)
    sales_j = Journal.search([("company_id", "=", company.id), ("type", "=", "sale")], limit=1)
    cash_j = Journal.search([("company_id", "=", company.id), ("type", "=", "cash")], limit=1)
    if not cash_j:
        cash_j = Journal.create({
            "name": "POS Cash",
            "code": "PCSH",
            "type": "cash",
            "company_id": company.id,
        })
    cash_j.write({"loss_account_id": exp_acc.id, "profit_account_id": inc_acc.id})
    bank_j = Journal.search([("company_id", "=", company.id), ("type", "=", "bank")], limit=1)
    gen_j = Journal.search([("company_id", "=", company.id), ("type", "=", "general")], limit=1)

    # Analytic plan & branch
    plan = env["account.analytic.plan"].search([], limit=1) or env["account.analytic.plan"].create({"name": "Branches"})
    branch_analytic = env["account.analytic.account"].create({
        "name": "Lagos Victoria Island",
        "plan_id": plan.id,
        "company_id": company.id,
    })

    # Warehouses
    wh_main = env["stock.warehouse"].search([("company_id", "=", company.id)], limit=1)
    if not wh_main:
        wh_main = env["stock.warehouse"].create({
            "name": "VI Main Warehouse",
            "code": "VIM",
            "company_id": company.id,
        })
    wh_main.branch_analytic_account_id = branch_analytic.id
    wh_other = env["stock.warehouse"].create({
        "name": "Ikeja Overflow",
        "code": "IKJ",
        "company_id": company.id,
    })
    env.ref("stock.stock_location_suppliers").valuation_account_id = stock_in_acc.id
    # Leave stock_location_customers.valuation_account_id unset so POS closing entry handles COGS without double-crediting stock_val_acc

    categ = env["product.category"].create({
        "name": "R1 Retail Category",
        "property_cost_method": "fifo",
        "property_valuation": "real_time",
        "property_stock_journal": gen_j.id,
        "property_stock_valuation_account_id": stock_val_acc.id,
    })
    product = env["product.product"].create({
        "name": "R1 Retail Product",
        "type": "consu",
        "is_storable": True,
        "categ_id": categ.id,
        "standard_price": 1000.0,
        "list_price": 1500.0,
        "available_in_pos": True,
        "property_account_income_id": inc_acc.id,
        "property_account_expense_id": exp_acc.id,
        "taxes_id": [Command.clear()],
        "supplier_taxes_id": [Command.clear()],
    })
    vendor = env["res.partner"].create({"name": "NG Supplier Ltd", "supplier_rank": 1})
    customer = env["res.partner"].create({"name": "NG Credit Customer", "customer_rank": 1, "credit_limit": 5000.0})

    # SoD Users
    req_approver = env["res.users"].create({
        "name": "R1 Req Approver", "login": "r1_req_app", "email": "r1_req@zgil.test",
        "company_ids": [Command.set([company.id])], "company_id": company.id,
        "group_ids": [Command.set([
            env.ref("zgil_approval.group_requisition_approver").id,
            env.ref("purchase_request.group_purchase_request_manager").id,
        ])],
    })
    pay_approver = env["res.users"].create({
        "name": "R1 Pay Approver", "login": "r1_pay_app", "email": "r1_pay@zgil.test",
        "company_ids": [Command.set([company.id])], "company_id": company.id,
        "group_ids": [Command.set([
            env.ref("zgil_approval.group_payment_approver").id,
            env.ref("account.group_account_manager").id,
        ])],
    })
    user_no_wh = env["res.users"].create({
        "name": "R1 No WH User", "login": "r1_no_wh", "email": "r1_nowh@zgil.test",
        "company_ids": [Command.set([company.id])], "company_id": company.id,
        "group_ids": [Command.set([env.ref("stock.group_stock_user").id])],
    })
    user_wh1 = env["res.users"].create({
        "name": "R1 WH1 User", "login": "r1_wh1", "email": "r1_wh1@zgil.test",
        "company_ids": [Command.set([company.id])], "company_id": company.id,
        "group_ids": [Command.set([env.ref("stock.group_stock_user").id])],
        "allowed_warehouse_ids": [Command.set([wh_main.id])],
    })
    cashier_user = env["res.users"].create({
        "name": "R1 Cashier", "login": "r1_cashier", "email": "r1_cashier@zgil.test",
        "company_ids": [Command.set([company.id])], "company_id": company.id,
        "group_ids": [Command.set([env.ref("point_of_sale.group_pos_user").id])],
    })
    client_admin = env["res.users"].create({
        "name": "R1 Client Admin", "login": "r1_cadmin", "email": "r1_cadmin@zgil.test",
        "company_ids": [Command.set([company.id])], "company_id": company.id,
        "group_ids": [Command.set([
            env.ref("base.group_erp_manager").id,
            env.ref("stock.group_stock_manager").id,
        ])],
    })

    print("=== 2. Purchase Request (PRC-01, PRC-03) -> Tier Approval (PRC-02) ===", flush=True)
    env["stock.quant"]._update_available_quantity(product, wh_other.lot_stock_id, 20.0)
    env.invalidate_all()

    Model = env["ir.model"]
    env["tier.definition"].create({
        "name": "R1 Requisition Approval",
        "model_id": Model._get_id("purchase.request"),
        "review_type": "group",
        "reviewer_group_id": env.ref("zgil_approval.group_requisition_approver").id,
        "company_id": company.id,
    })
    pr = env["purchase.request"].with_company(company).create({
        "picking_type_id": wh_main.in_type_id.id,
        "company_id": company.id,
        "line_ids": [Command.create({
            "product_id": product.id,
            "product_qty": 10.0,
            "product_uom_id": product.uom_id.id,
        })],
    })
    assert pr.line_ids[0].other_warehouse_stock_qty == 20.0, "PRC-03 failed"
    assert "IKJ" in pr.line_ids[0].stock_warning_msg, "PRC-03 warning msg missing"
    pr.button_to_approve()
    try:
        pr.button_approved()
        raise AssertionError("PRC-02 should block unapproved requisition")
    except ValidationError:
        pass
    pr.request_validation()
    pr.with_user(req_approver).validate_tier()
    pr.button_approved()
    assert pr.state == "approved", "PRC-02 approval failed"

    print("=== 3. PO -> Receipt -> 3-Way Match (AP-02) -> Payment Approval (AP-10) ===", flush=True)
    po = env["purchase.order"].with_company(company).create({
        "partner_id": vendor.id,
        "company_id": company.id,
        "order_line": [Command.create({
            "product_id": product.id,
            "product_qty": 4.0,
            "price_unit": 1000.0,
        })],
    })
    po.button_confirm()
    picking = po.picking_ids[0]
    for m in picking.move_ids:
        m.quantity = 4.0
        m.picked = True
    picking.with_context(skip_backorder=True).button_validate()

    # Separate storable product (periodic valuation) for AP-02 3-way mismatch test so real_time stock_val_acc stays clean
    categ_ap = env["product.category"].create({
        "name": "R1 AP Mismatch Category",
        "property_cost_method": "fifo",
        "property_valuation": "periodic",
    })
    product_ap = env["product.product"].create({
        "name": "R1 AP Mismatch Item",
        "type": "consu",
        "is_storable": True,
        "categ_id": categ_ap.id,
        "standard_price": 1000.0,
        "taxes_id": [Command.clear()],
        "supplier_taxes_id": [Command.clear()],
    })
    po_ap = env["purchase.order"].with_company(company).create({
        "partner_id": vendor.id,
        "company_id": company.id,
        "order_line": [Command.create({
            "product_id": product_ap.id,
            "product_qty": 10.0,
            "price_unit": 1000.0,
        })],
    })
    po_ap.button_confirm()
    pick_ap = po_ap.picking_ids[0]
    for m in pick_ap.move_ids:
        m.quantity = 4.0
        m.picked = True
    pick_ap.with_context(skip_backorder=True).button_validate()

    bill = env["account.move"].with_company(company).create({
        "move_type": "in_invoice",
        "partner_id": vendor.id,
        "journal_id": purchase_j.id,
        "company_id": company.id,
        "invoice_date": fields.Date.today(),
        "invoice_line_ids": [Command.create({
            "product_id": product_ap.id,
            "purchase_line_id": po_ap.order_line[0].id,
            "quantity": 6.0,
            "price_unit": 1000.0,
            "account_id": exp_acc.id,
        })],
    })
    assert bill.zgil_match_status == "mismatch", "AP-02 mismatch not detected"
    bill.action_post()
    assert bill.zgil_payment_hold, "AP-02 payment hold not set"

    reg = env["account.payment.register"].with_company(company).with_context(
        active_model="account.move", active_ids=bill.ids
    ).create({"journal_id": bank_j.id})
    try:
        reg._create_payments()
        raise AssertionError("AP-02 should block payment while on hold")
    except ValidationError:
        pass

    bill.with_user(pay_approver).action_release_payment_hold()
    assert not bill.zgil_payment_hold

    # AP-10 outbound payment tier approval
    env["tier.definition"].create({
        "name": "R1 Outbound Payment Approval",
        "model_id": Model._get_id("account.payment"),
        "review_type": "group",
        "reviewer_group_id": env.ref("zgil_approval.group_payment_approver").id,
        "definition_domain": "[('payment_type', '=', 'outbound')]",
        "company_id": company.id,
    })
    outbound_pay = env["account.payment"].with_company(company).create({
        "payment_type": "outbound",
        "partner_type": "supplier",
        "partner_id": vendor.id,
        "amount": 2000.0,
        "journal_id": bank_j.id,
        "company_id": company.id,
    })
    try:
        outbound_pay.action_post()
        raise AssertionError("AP-10 should block unapproved outbound payment")
    except ValidationError:
        pass
    outbound_pay.request_validation()
    outbound_pay.with_user(pay_approver).validate_tier()
    outbound_pay.action_post()
    assert outbound_pay.state in ("in_process", "paid"), "AP-10 payment post failed"

    print("=== 4. POS Sale (POS-02, POS-47) -> Session Close Variance Reason (POS-33) ===", flush=True)
    pm_cash = env["pos.payment.method"].create({
        "name": "NGN Cash", "is_cash_count": True, "journal_id": cash_j.id, "company_id": company.id,
    })
    pm_later = env["pos.payment.method"].create({
        "name": "NGN Customer Account", "company_id": company.id,
    })
    pos_cfg = env["pos.config"].create({
        "name": "VI Register 1",
        "company_id": company.id,
        "journal_id": sales_j.id,
        "cash_control": True,
        "branch_analytic_account_id": branch_analytic.id,
        "zgil_variance_tolerance": 0.0,
        "payment_method_ids": [Command.set([pm_cash.id, pm_later.id])],
    })
    session = env["pos.session"].create({"config_id": pos_cfg.id})
    session.action_pos_session_open()
    env.cr.commit()

    def _pos_order(amt, pm, partner_rec=False):
        uid = str(uuid.uuid4())
        return {
            "uuid": uid,
            "name": f"POS {uid[:8]}",
            "session_id": session.id,
            "user_id": env.user.id,
            "partner_id": partner_rec.id if partner_rec else False,
            "date_order": fields.Datetime.to_string(fields.Datetime.now()),
            "amount_total": amt,
            "amount_paid": amt,
            "amount_tax": 0.0,
            "amount_return": 0.0,
            "state": "paid",
            "lines": [[0, 0, {
                "product_id": product.id,
                "qty": 1.0,
                "price_unit": amt,
                "price_subtotal": amt,
                "price_subtotal_incl": amt,
                "discount": 0.0,
            }]],
            "payment_ids": [[0, 0, {
                "payment_method_id": pm.id,
                "amount": amt,
                "payment_date": fields.Datetime.to_string(fields.Datetime.now()),
            }]],
        }

    # POS-47: 6000 > credit_limit 5000 blocked
    try:
        env["pos.order"].sync_from_ui([_pos_order(6000.0, pm_later, customer)])
        raise AssertionError("POS-47 should block pay_later above credit limit")
    except ValidationError:
        pass

    env["pos.order"].sync_from_ui([
        _pos_order(2000.0, pm_later, customer),
        _pos_order(1500.0, pm_cash, False),
    ])
    expected_dist = {str(branch_analytic.id): 100}
    for line in session.order_ids.lines:
        assert line.analytic_distribution == expected_dist, "POS-02 order line analytic missing"

    # POS-33: close with 100 variance without reason -> blocked
    session.invalidate_recordset()
    session.cash_register_balance_end_real = session.cash_register_balance_start + 1400.0
    env.flush_all()
    try:
        res = session.action_pos_session_closing_control()
        raise AssertionError(
            f"POS-33 should block close without variance reason (res={res}, state={session.state}, diff={session.cash_register_difference}, "
            f"end={session.cash_register_balance_end}, end_real={session.cash_register_balance_end_real}, "
            f"tol={session.config_id.zgil_variance_tolerance})"
        )
    except ValidationError:
        pass
    session.set_zgil_variance_reason("Verified till short NGN 100")
    res2 = session.action_pos_session_closing_control()
    assert session.state == "closed", f"POS-33 close with reason failed: state={session.state} res2={res2}"

    print("=== 5. Valuation-vs-GL Check (INT-07) & Dynamic Reports ===", flush=True)
    # Remove wh_other manual quant so only wh_main real_time valued stock is compared
    env["stock.quant"]._update_available_quantity(product, wh_other.lot_stock_id, -20.0)
    chk = env["zgil.valuation.gl.check"].with_company(company).create({"company_id": company.id})
    row = chk.line_ids.filtered(lambda l: l.account_id == stock_val_acc)
    assert row and not row.has_variance and abs(row.variance) < 0.01, (
        f"INT-07 variance={row.variance} val={row.valuation_total} gl={row.gl_balance} "
        f"pickings={[(p.name, p.state) for p in session.picking_ids]} "
        f"amls={[(m.move_id.name, m.balance) for m in env['account.move.line'].search([('account_id', '=', stock_val_acc.id)])]}"
    )

    # Verify om_dynamic_reports Trial Balance / P&L / Balance Sheet models instantiate & compute
    for rep_model in ("om.dynamic.report.trial.balance", "om.dynamic.report.balance.sheet", "om.dynamic.report.profit.loss"):
        rep = env[rep_model].with_company(company)
        opts = rep._om_default_options()
        assert opts and rep._om_prepare(opts) is not None, f"{rep_model} failed"

    print("=== 6. Security & SoD Review ===", flush=True)
    assert env["stock.warehouse"].with_user(user_no_wh).search_count([]) == 0, "INV-05 empty user leak"
    assert env["stock.warehouse"].with_user(user_wh1).search([]) == wh_main, "INV-05 wh1 user leak"
    admin_whs = env["stock.warehouse"].with_user(client_admin).search([("company_id", "=", company.id)])
    assert wh_main in admin_whs and wh_other in admin_whs, "INV-05 client admin exempt failed"

    paid_order = session.order_ids[0]
    try:
        paid_order.with_user(cashier_user).unlink()
        raise AssertionError("PRL-05 cashier delete should be blocked")
    except (UserError, AccessError):
        pass

    reviews = env["tier.review"].search([("company_id", "=", company.id), ("status", "=", "approved")])
    assert len(reviews) >= 2, "DR-06 Authorization History reviews missing"

    print("R1_E2E_ALL_PASSED: PRC-01/02/03, AP-02/10, POS-02/33/47, INT-07 (0.00 variance), INV-05, PRL-05, DR-06", flush=True)
    env.cr.rollback()


if "env" in globals():
    run_r1_e2e(env)
