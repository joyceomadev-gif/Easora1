# -*- coding: utf-8 -*-
"""
Repeatable l10n_ng (Nigeria) Seed Company Script for Sprint 0/1+ Testing.
Run inside an Odoo 19 shell:
  Get-Content scripts/seed_l10n_ng.py -Raw | docker exec -i <container> odoo shell -d <db> --no-http --logfile=
"""
from odoo import Command


def seed_l10n_ng(env):
    # 1. Ensure l10n_ng module is installed
    l10n_ng = env["ir.module.module"].search([("name", "=", "l10n_ng")], limit=1)
    if l10n_ng and l10n_ng.state != "installed":
        l10n_ng.button_immediate_install()
        env.cr.commit()

    ng_country = env.ref("base.ng")
    ngn_currency = env.ref("base.NGN")
    if not ngn_currency.active:
        ngn_currency.active = True

    # 2. Find or create Nigerian test company
    company = env["res.company"].search([("name", "=", "ZGIL Nigeria Test Co")], limit=1)
    if not company:
        company = env["res.company"].create({
            "name": "ZGIL Nigeria Test Co",
            "country_id": ng_country.id,
            "currency_id": ngn_currency.id,
            "vat": "NG1234567890",
        })
    else:
        company.write({
            "country_id": ng_country.id,
            "currency_id": ngn_currency.id,
        })

    # Switch env to the Nigerian company
    env = env(context=dict(env.context, allowed_company_ids=[company.id]))
    env.user.write({"company_ids": [Command.link(company.id)], "company_id": company.id})

    # 3. Load l10n_ng Chart of Accounts if no accounts exist for this company
    has_accounts = env["account.account"].with_company(company).search_count([("company_ids", "in", company.id)])
    if not has_accounts:
        ChartTemplate = env["account.chart.template"].with_company(company)
        try:
            ChartTemplate.try_loading("ng", company=company, install_demo=False)
        except Exception:
            # Fallback if chart code differs or already partially loaded
            pass

    # 4. Ensure core journals exist (General, Sales, Purchase, Cash/Bank)
    Journal = env["account.journal"].with_company(company)
    default_income = env["account.account"].with_company(company).search([
        ("company_ids", "in", company.id), ("account_type", "=", "income")
    ], limit=1)
    default_expense = env["account.account"].with_company(company).search([
        ("company_ids", "in", company.id), ("account_type", "=", "expense")
    ], limit=1)

    for jtype, jname, jcode in [
        ("general", "Miscellaneous Operations", "MISC"),
        ("sale", "Customer Invoices", "INV"),
        ("purchase", "Vendor Bills", "BILL"),
        ("cash", "Cash", "CSH1"),
        ("bank", "Bank", "BNK1"),
    ]:
        if not Journal.search([("company_id", "=", company.id), ("type", "=", jtype)], limit=1):
            vals = {"name": jname, "code": jcode, "type": jtype, "company_id": company.id}
            if jtype == "sale" and default_income:
                vals["default_account_id"] = default_income.id
            elif jtype == "purchase" and default_expense:
                vals["default_account_id"] = default_expense.id
            Journal.create(vals)

    # 5. Ensure WHT (Withholding Tax) & Bank Reconciliation Model exist
    Tax = env["account.tax"].with_company(company)
    wht_tax = Tax.search([("company_id", "=", company.id), ("name", "ilike", "WHT")], limit=1)
    if not wht_tax:
        wht_tax = Tax.create({
            "name": "WHT 5% (Nigeria)",
            "amount": -5.0,
            "amount_type": "percent",
            "type_tax_use": "purchase",
            "company_id": company.id,
        })

    if "account.reconcile.model" in env:
        RecModel = env["account.reconcile.model"].with_company(company)
        if not RecModel.search([("company_id", "=", company.id), ("name", "=", "NG Bank Charges")], limit=1):
            bank_fee_acc = env["account.account"].with_company(company).search([
                ("company_ids", "in", company.id), ("account_type", "=", "expense")
            ], limit=1)
            if bank_fee_acc:
                RecModel.create({
                    "name": "NG Bank Charges",
                    "rule_type": "writeoff_button",
                    "company_id": company.id,
                    "line_ids": [Command.create({
                        "account_id": bank_fee_acc.id,
                        "amount_type": "percentage",
                        "amount_string": "100",
                    })],
                })

    # 6. Ensure Warehouse exists
    Warehouse = env["stock.warehouse"].with_company(company)
    warehouse = Warehouse.search([("company_id", "=", company.id)], limit=1)
    if not warehouse:
        warehouse = Warehouse.create({
            "name": "Lagos Main Warehouse",
            "code": "LOS",
            "company_id": company.id,
        })

    # 7. Ensure POS Config exists (if point_of_sale is installed)
    pos_config = None
    if "pos.config" in env:
        PosConfig = env["pos.config"].with_company(company)
        pos_config = PosConfig.search([("company_id", "=", company.id)], limit=1)
        if not pos_config:
            cash_journal = Journal.search([("company_id", "=", company.id), ("type", "=", "cash")], limit=1)
            pm_ids = []
            if cash_journal:
                PosPM = env["pos.payment.method"].with_company(company)
                cash_pm = PosPM.search([("company_id", "=", company.id), ("is_cash_count", "=", True)], limit=1)
                if not cash_pm:
                    cash_pm = PosPM.create({
                        "name": "Cash (NGN)",
                        "is_cash_count": True,
                        "journal_id": cash_journal.id,
                        "company_id": company.id,
                    })
                pm_ids.append(cash_pm.id)
            pos_config = PosConfig.create({
                "name": "Lagos Till 1",
                "company_id": company.id,
                "payment_method_ids": [Command.set(pm_ids)] if pm_ids else [],
            })

    # 8. Sample Products & Partners
    Product = env["product.product"].with_company(company)
    for code, name, price, cost in [
        ("NG-PROD-001", "Lagos Retail Item A", 2500.0, 1800.0),
        ("NG-PROD-002", "Lagos Retail Item B", 5000.0, 3500.0),
    ]:
        if not Product.search([("default_code", "=", code)], limit=1):
            Product.create({
                "name": name,
                "default_code": code,
                "type": "consu",
                "is_storable": True,
                "list_price": price,
                "standard_price": cost,
                "available_in_pos": True,
                "company_id": company.id,
            })

    Partner = env["res.partner"].with_company(company)
    for pname, email, rank_field in [
        ("NG Retail Customer Ltd", "customer@ngtest.local", "customer_rank"),
        ("NG Supply Vendor Ltd", "vendor@ngtest.local", "supplier_rank"),
    ]:
        if not Partner.search([("name", "=", pname)], limit=1):
            Partner.create({
                "name": pname,
                "email": email,
                "country_id": ng_country.id,
                rank_field: 1,
                "company_id": company.id,
            })

    env.cr.commit()
    print(
        f"SEED_L10N_NG_OK: company={company.name} (id={company.id}), "
        f"currency={company.currency_id.name}, warehouse={warehouse.code}, "
        f"wht={wht_tax.name}, pos_config={pos_config.name if pos_config else 'N/A'}"
    )


if "env" in globals():
    seed_l10n_ng(env)
