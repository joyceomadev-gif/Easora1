# Third-Party Modules and Notices

This repository includes third-party open-source modules stored in `addons/third_party/` to provide a full-featured community accounting suite for Odoo 19 Community Edition.

## Vendor & Author Attribution

- **Vendor / Author:** [Odoo Mates](https://www.odoomates.tech)
- **Co-author (for reporting foundations):** Odoo SA
- **Upstream Source:** Odoo 19 Accounting Community Bundle

## Licensing

- **License:** GNU Lesser General Public License v3.0 (`LGPL-3`)
- **Compatibility:**
  - LGPL-3 explicitly allows commercial hosting, multi-tenant SaaS delivery, and inclusion in public code repositories.
  - License headers and notices inside each module directory have been preserved intact.
  - Any upstream modifications to these specific module directories must be maintained and distributed under LGPL-3. Platform-specific orchestrations and extensions should remain in dedicated modules (`addons/shared/` or `addons/customers/`) rather than inline patches.

## Module Catalog

### Pre-installed in Template Database (`odoo_template_base`)
The entire `om_account_accountant` suite is baked into the tenant container images and pre-installed in the baseline template database (`odoo_template_base`) for a 100% turnkey Enterprise-identical accounting experience:

| Technical Name | Name / Purpose |
|---|---|
| `om_account_accountant` | Full Accounting Community Suite meta-module |
| `accounting_pdf_reports` | Financial PDF Reports (Balance Sheet, Profit & Loss, Partner Ledger, Trial Balance) |
| `om_account_asset` | Fixed asset management and depreciation boards |
| `om_account_bank_statement_import` | Bank statement file import engine |
| `om_account_budget` | Financial budget management and tracking |
| `om_account_cash_forecast` | Cash flow forecasting and projections |
| `om_account_check_printing` | Check printing and bank check layouts |
| `om_account_daily_reports` | Daily transaction books and daybook reports |
| `om_account_followup` | Customer payment follow-up levels and reminder emails |
| `om_account_reconcile` | Bank and account reconciliation interface |
| `om_currency_rate_update` | Automated currency exchange rate synchronization |
| `om_currency_revaluation` | Unrealized currency exchange revaluation |
| `om_dynamic_reports` | Interactive dynamic financial reports |
| `om_fiscal_year` | Fiscal year and period management |
| `om_print_journal_entry` | Printable journal entry PDF reports |
| `om_recurring_payments` | Recurring journal entry templates |
| `om_report_engine` | Core reporting engine for dynamic reports |
| `om_spreadsheet_account` | Spreadsheet accounting dashboard integration |
| `om_spreadsheet_account_asset` | Spreadsheet asset reporting |
| `om_spreadsheet_account_budget` | Spreadsheet budget reporting |
| `om_spreadsheet_account_followup` | Spreadsheet follow-up dashboard |
