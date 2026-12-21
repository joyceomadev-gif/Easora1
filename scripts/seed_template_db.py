#!/usr/bin/env python3
"""
Seed Template Databases for SaaS Platform
Supports:
  - 'base': Minimal platform baseline (base, web, mail, zgil_theme, saas_client)
  - 'retail': Industry vertical for Retail (cloned from base + Nigeria CoA + POS + Stock + Accounting)
  - 'all': Seeds base and retail in order
"""
import os
import sys
import json
import argparse
import subprocess

# Parse .env if present
env_file = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env")
env_vars = {}
if os.path.exists(env_file):
    with open(env_file, "r") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env_vars[k.strip()] = v.strip()

DB_PASSWORD = os.getenv("DB_PASSWORD") or env_vars.get("DB_PASSWORD", "odoo")
BASE_TEMPLATE = "easorar_template_base"
VERTICAL_TEMPLATES = {
    "retail": {
        "db_name": "easorar_template_retail",
        "label": "Retail Core",
        "modules": (
            "point_of_sale,pos_hr,pos_discount,loyalty,stock,stock_account,product_expiry,"
            "purchase,purchase_request,sale_management,account,l10n_ng,accounting_pdf_reports,"
            "om_dynamic_reports,om_report_engine,om_account_reconcile,om_account_bank_statement_import,"
            "base_tier_validation,account_move_tier_validation,purchase_tier_validation,"
            "sale_tier_validation,au_restrict_negative_stock,"
            "zgil_approval,zgil_pos_ext,zgil_finance_ext,zgil_stock_ext,zgil_purchase_ext,zgil_sales_ext,zgil_reporting"
        ),
    },
    "finance": {
        "db_name": "easorar_template_finance",
        "label": "Finance Pro",
        "modules": (
            "point_of_sale,pos_hr,pos_discount,loyalty,stock,stock_account,product_expiry,"
            "purchase,purchase_request,sale_management,account,l10n_ng,accounting_pdf_reports,"
            "om_dynamic_reports,om_report_engine,om_account_reconcile,om_account_bank_statement_import,"
            "base_tier_validation,account_move_tier_validation,purchase_tier_validation,"
            "sale_tier_validation,au_restrict_negative_stock,"
            "zgil_approval,zgil_pos_ext,zgil_finance_ext,zgil_stock_ext,zgil_purchase_ext,zgil_sales_ext,"
            "om_account_asset,zgil_asset_ext,om_account_budget,zgil_budget,zgil_payment_order_approval,"
            "account_payment_order,account_payment_mode,account_payment_partner,om_account_followup,"
            "customer_statement,om_account_cash_forecast,om_account_check_printing,om_currency_rate_update,"
            "om_currency_revaluation,om_fiscal_year,om_recurring_payments,mis_builder,bi_sql_editor,report_xlsx,zgil_reporting"
        ),
    },
    "service": {
        "db_name": "easorar_template_service",
        "label": "Service Tier",
        "modules": (
            "point_of_sale,pos_hr,pos_discount,loyalty,stock,stock_account,product_expiry,"
            "purchase,purchase_request,sale_management,account,l10n_ng,accounting_pdf_reports,"
            "om_dynamic_reports,om_report_engine,om_account_reconcile,om_account_bank_statement_import,"
            "base_tier_validation,account_move_tier_validation,purchase_tier_validation,"
            "sale_tier_validation,au_restrict_negative_stock,"
            "zgil_approval,zgil_pos_ext,zgil_finance_ext,zgil_stock_ext,zgil_purchase_ext,zgil_sales_ext,"
            "crm,project,sale_project,hr_timesheet,sale_timesheet,web_timeline,helpdesk_mgmt,"
            "zgil_project_ext,zgil_timesheet_ext"
        ),
    },
    "warehouse": {
        "db_name": "easorar_template_warehouse",
        "label": "Warehouse Pro",
        "modules": (
            "point_of_sale,pos_hr,pos_discount,loyalty,stock,stock_account,product_expiry,"
            "purchase,purchase_request,sale_management,account,l10n_ng,accounting_pdf_reports,"
            "om_dynamic_reports,om_report_engine,om_account_reconcile,om_account_bank_statement_import,"
            "base_tier_validation,account_move_tier_validation,purchase_tier_validation,"
            "sale_tier_validation,au_restrict_negative_stock,"
            "zgil_approval,zgil_pos_ext,zgil_finance_ext,zgil_stock_ext,zgil_purchase_ext,zgil_sales_ext,"
            "quality_control_oca,quality_control_stock_oca,stock_landed_costs,zgil_reporting"
        ),
    },
}

def run_cmd(cmd, check=True):
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if result.returncode != 0 and "already exists" not in result.stderr:
        print(f"Command Error: {result.stderr.strip()}", file=sys.stderr)
        if check:
            raise RuntimeError(f"Command failed: {cmd}\nStderr: {result.stderr.strip()}")
    return result

def resolve_compose_runtime():
    """Discover the active Compose filestore volume and control network dynamically."""
    volume_name = None
    network_name = None
    try:
        cid = subprocess.check_output(
            "docker compose ps -q master-odoo", shell=True, text=True
        ).strip()
        if cid:
            info = json.loads(subprocess.check_output(f"docker inspect {cid}", shell=True, text=True))[0]
            for m in info.get("Mounts", []):
                if m.get("Destination") == "/var/lib/odoo" and m.get("Type") == "volume":
                    volume_name = m.get("Name")
                    break
            nets = list((info.get("NetworkSettings", {}).get("Networks") or {}).keys())
            if nets:
                network_name = next((n for n in nets if "control" in n), nets[0])
    except Exception:
        pass
    if not volume_name or not network_name:
        try:
            cfg = json.loads(subprocess.check_output("docker compose config --format json", shell=True, text=True))
            proj = cfg.get("name", "odoo-saas")
            volume_name = volume_name or (cfg.get("volumes", {}).get("odoo-filestore", {}).get("name") or f"{proj}_odoo-filestore")
            network_name = network_name or (cfg.get("networks", {}).get("saas_control_net", {}).get("name") or "saas_control_net")
        except Exception:
            volume_name = volume_name or "odoo-saas_odoo-filestore"
            network_name = network_name or "saas_control_net"
    return network_name, volume_name


def psql_exec(sql_stmt):
    escaped_sql = sql_stmt.replace('"', '\\"')
    cmd = f'docker compose exec -T db psql -U postgres -d postgres -c "{escaped_sql}"'
    return run_cmd(cmd)

def db_exists(dbname):
    res = run_cmd(f'docker compose exec -T db psql -U postgres -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname=\'{dbname}\';"', check=False)
    return res.stdout.strip() == "1"

def drop_db(dbname):
    if db_exists(dbname):
        print(f"Terminating connections and dropping database '{dbname}'...")
        psql_exec(f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '{dbname}' AND pid <> pg_backend_pid();")
        psql_exec(f'ALTER DATABASE "{dbname}" WITH IS_TEMPLATE = false;')
        psql_exec(f'DROP DATABASE IF EXISTS "{dbname}";')

def lock_db(dbname):
    print(f"Locking connections on '{dbname}' for safe template cloning...")
    psql_exec(f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '{dbname}' AND pid <> pg_backend_pid();")
    psql_exec(f'ALTER DATABASE "{dbname}" WITH ALLOW_CONNECTIONS = false;')

def unlock_db(dbname):
    psql_exec(f'ALTER DATABASE "{dbname}" WITH ALLOW_CONNECTIONS = true;')

def seed_base(force=False):
    print(f"\n==========================================")
    print(f"Seeding Base Template Database: {BASE_TEMPLATE}")
    print(f"==========================================")
    if db_exists(BASE_TEMPLATE):
        if not force:
            print(f"Base template '{BASE_TEMPLATE}' already exists. Use --force to recreate.")
            return
        drop_db(BASE_TEMPLATE)

    print(f"1. Creating database '{BASE_TEMPLATE}'...")
    psql_exec(f'CREATE DATABASE "{BASE_TEMPLATE}" OWNER odoo;')
    unlock_db(BASE_TEMPLATE)

    print("2. Installing lean SaaS modules (base, web, mail, mail_bot, zgil_theme, saas_client)...")
    base_modules = "base,web,mail,mail_bot,zgil_theme,saas_client"
    run_cmd(f'docker compose exec -T master-odoo odoo -d {BASE_TEMPLATE} -i {base_modules} --stop-after-init')
    print("   Base modules installed successfully.")

    lock_db(BASE_TEMPLATE)
    print(f"Base template '{BASE_TEMPLATE}' successfully created and locked.")

def seed_vertical(key, force=False):
    cfg = VERTICAL_TEMPLATES[key]
    tmpl_db = cfg["db_name"]
    label = cfg["label"]
    vertical_modules = cfg["modules"]
    print(f"\n==========================================")
    print(f"Seeding {label} Template Database: {tmpl_db}")
    print(f"==========================================")
    if not db_exists(BASE_TEMPLATE):
        print(f"Base template '{BASE_TEMPLATE}' not found! Creating it first...")
        seed_base(force=False)

    if db_exists(tmpl_db):
        if not force:
            print(f"{label} template '{tmpl_db}' already exists. Use --force to recreate.")
            return
        drop_db(tmpl_db)

    print(f"1. Cloning '{BASE_TEMPLATE}' to '{tmpl_db}' via PostgreSQL...")
    unlock_db(BASE_TEMPLATE)
    psql_exec(f'CREATE DATABASE "{tmpl_db}" TEMPLATE "{BASE_TEMPLATE}" OWNER odoo;')
    lock_db(BASE_TEMPLATE)
    unlock_db(tmpl_db)

    print("2. Setting company country to Nigeria (NG) & currency to NGN...")
    stmts = [
        "UPDATE res_company SET currency_id = (SELECT id FROM res_currency WHERE name = 'NGN') WHERE id = 1;",
        "UPDATE res_partner SET country_id = (SELECT id FROM res_country WHERE code = 'NG') WHERE id = (SELECT partner_id FROM res_company WHERE id = 1);",
        "UPDATE res_currency SET active = true WHERE name = 'NGN';"
    ]
    for stmt in stmts:
        run_cmd(f'docker compose exec -T db psql -U postgres -d {tmpl_db} -c "{stmt}"')

    print(f"3. Installing {label} suite in container...")
    network_name, volume_name = resolve_compose_runtime()
    mem_limit = "1024m" if key == "finance" else "768m"
    run_cmd(
        f"docker run --rm --network {network_name} --memory {mem_limit} --memory-swap {mem_limit} "
        f"-v {volume_name}:/var/lib/odoo "
        f"-e HOST=db -e PORT=5432 -e USER=odoo -e PASSWORD={DB_PASSWORD} "
        f"-e PGHOST=db -e PGPORT=5432 -e PGUSER=odoo -e PGPASSWORD={DB_PASSWORD} "
        f"odoo-tenant:19.0 odoo --db_host=db --db_port=5432 --db_user=odoo "
        f"-d {tmpl_db} -i {vertical_modules} --no-http --stop-after-init --logfile="
    )
    print(f"   {label} modules installed successfully.")

    print(f"4. Applying {label} preset (AVCO costing, real_time valuation, COGS location, pos_discount) & scrubbing...")
    preset_script = f'retail_modules = "{vertical_modules}"\n' + """
import odoo
from odoo import fields

# 1. Configure product categories to AVCO + Real-Time Automated Valuation
for cat in env['product.category'].search([]):
    cat.write({
        'property_cost_method': 'average',
        'property_valuation': 'real_time'
    })
print('Product categories set to AVCO + real_time valuation.')

# 2. Configure stock locations valuation accounts (required in Odoo 19 for COGS)
cogs_account = env['account.account'].search([('code', '=', '600000')], limit=1)
if cogs_account:
    cogs_account.write({
        'name': 'Cost of Goods Sold',
        'account_type': 'expense_direct_cost',
    })
else:
    cogs_account = env['account.account'].search([('account_type', '=', 'expense_direct_cost')], limit=1) or env['account.account'].search([('account_type', '=', 'expense')], limit=1)

for loc in env['stock.location'].search([('usage', 'in', ['customer', 'inventory'])]):
    loc.write({'valuation_account_id': cogs_account.id})
print('Stock locations (customer/inventory) mapped to COGS account:', cogs_account.code, cogs_account.name, cogs_account.account_type)

# 3. Create Cash and Bank POS Payment Methods
cash_journal = env['account.journal'].search([('type', '=', 'cash')], limit=1)
if not cash_journal:
    cash_account = env['account.account'].search([('account_type', '=', 'asset_cash')], limit=1)
    cash_journal = env['account.journal'].create({
        'name': 'Cash',
        'type': 'cash',
        'code': 'CSH1',
        'default_account_id': cash_account.id if cash_account else False,
    })

rec_acc = env['account.account'].search([('account_type', '=', 'asset_receivable'), ('reconcile', '=', True)], limit=1)
cash_pm = env['pos.payment.method'].search([('journal_id', '=', cash_journal.id)], limit=1)
if not cash_pm:
    cash_pm = env['pos.payment.method'].create({
        'name': 'Cash',
        'journal_id': cash_journal.id,
        'receivable_account_id': rec_acc.id if rec_acc else False,
        'is_cash_count': True,
    })
else:
    cash_pm.write({'receivable_account_id': rec_acc.id if rec_acc else False, 'is_cash_count': True})

bank_journal = env['account.journal'].search([('type', '=', 'bank')], limit=1)
bank_pm = env['pos.payment.method'].search([('journal_id', '=', bank_journal.id)], limit=1) if bank_journal else False
if not bank_pm and bank_journal:
    bank_pm = env['pos.payment.method'].create({
        'name': 'Bank / Card',
        'journal_id': bank_journal.id,
        'receivable_account_id': rec_acc.id if rec_acc else False,
    })

# 4. Setup default 'Main Register' pos.config with discount product & sequences
pos_config = env['pos.config'].search([], limit=1)
disc_prod = env.ref('pos_discount.product_product_consumable', raise_if_not_found=False)
pms = [cash_pm.id] + ([bank_pm.id] if bank_pm else [])
if not pos_config:
    pos_config = env['pos.config'].create({
        'name': 'Main Register',
        'payment_method_ids': [(6, 0, pms)],
        'module_pos_discount': True,
        'iface_discount': True,
        'discount_pc': 10.0,
        'discount_product_id': disc_prod.id if disc_prod else False,
    })
    pos_config._create_sequences()
else:
    pos_config.write({
        'payment_method_ids': [(6, 0, pms)],
        'module_pos_discount': True,
        'iface_discount': True,
        'discount_pc': 10.0,
        'discount_product_id': disc_prod.id if disc_prod else False,
    })
    if not pos_config.order_backend_seq_id:
        pos_config._create_sequences()
print('POS Main Register configured with payment methods and discount product.')

# 5. Scrub demo loyalty programs so merchants start with clean slate
if 'loyalty.card' in env:
    env['loyalty.card'].search([]).unlink()
if 'loyalty.program' in env:
    programs = env['loyalty.program'].search([])
    programs.write({'active': False})
    programs.unlink()
print('Loyalty programs scrubbed.')

# 6. Scrub demo hr.employee records so tenants start with no ghost staff
if 'hr.employee' in env:
    env['hr.employee'].search([]).unlink()
print('Employee records scrubbed.')

# 7. Ensure zero open POS sessions
open_sessions = env['pos.session'].search([('state', '!=', 'closed')])
for s in open_sessions:
    s.action_pos_session_closing_control()

# 8. Scrub install noise & excluded bloat modules
env['mail.message'].search([('model', 'in', ['hr.employee', 'loyalty.program', 'pos.config'])]).unlink()
excl_mods = env['ir.module.module'].search([
    ('state', '=', 'installed'),
    '|', '|',
    ('name', 'like', 'om_spreadsheet_account%'),
    ('name', 'like', 'spreadsheet_dashboard%'),
    ('name', 'in', ['hr_skills', 'hr_org_chart', 'iot_base', 'snailmail']),
])
req_mods = set(retail_modules.split(','))
safe_excl = excl_mods.filtered(lambda m: not (set(m.downstream_dependencies(m).mapped('name')) & req_mods))
if safe_excl:
    safe_excl.button_immediate_uninstall()

# 9. Pre-generate asset bundles so first tenant login avoids compile spike
env['ir.qweb']._pregenerate_assets_bundles()

env.cr.commit()
print('Preset, scrubbing, and asset pregeneration complete.')
"""
    # Run preset script via odoo shell
    process = subprocess.Popen(
        f'docker compose exec -T master-odoo odoo shell -d {tmpl_db} --no-http',
        shell=True,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )
    stdout, stderr = process.communicate(input=preset_script)
    if process.returncode != 0:
        print(f"Warning during preset/scrub: {stderr}")
    else:
        print("   " + "\n   ".join([line for line in stdout.split("\n") if "complete" in line or "configured" in line or "scrubbed" in line or "valuation" in line]))

    lock_db(tmpl_db)
    print(f"{label} template '{tmpl_db}' successfully created and locked.")

def main():
    parser = argparse.ArgumentParser(description="Seed SaaS Odoo Template Databases")
    parser.add_argument(
        "--template",
        choices=["base", "retail", "finance", "service", "warehouse", "all"],
        default="all",
        help="Which template to seed (default: all)"
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force drop and recreate templates if they already exist"
    )
    args = parser.parse_args()

    if args.template == "base":
        seed_base(force=args.force)
    elif args.template in VERTICAL_TEMPLATES:
        seed_vertical(args.template, force=args.force)
    elif args.template == "all":
        seed_base(force=args.force)
        for key in VERTICAL_TEMPLATES:
            seed_vertical(key, force=args.force)

if __name__ == "__main__":
    main()
