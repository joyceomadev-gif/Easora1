# Easorar 19 — Enterprise-Free Feature Replacement Plan

Goal: Ensure zero Odoo Enterprise (`OEEL-1`) dependencies, zero dead `upgrade_boolean` popups, and a single source of truth across the 5 target modules (**Accounting, Purchase, Inventory, POS, Project**) by wiring Settings toggles directly to existing `zgil_*` and LGPL-3 `addons/third_party/` modules and building clean-room Jetsoft-owned replacements for remaining gaps.

---

## 1. How Odoo 19 Settings Toggles Work

Odoo uses two standard mechanisms in `res.config.settings`:

1. **`module_<addon_name>` boolean field** (without `widget="upgrade_boolean"`): checking it and clicking **Save** installs/uninstalls `<addon_name>` automatically.
2. **Feature toggle field** (`config_parameter=...` or `related="company_id.<field>"`): enables/disables a feature inside an already-installed module without needing an extra addon install.

Removing `widget="upgrade_boolean"` and wiring each toggle to our own `zgil_*` or `addons/third_party/` module eliminates `UpgradeDialog` popups and external Odoo links while keeping Odoo's native UX.

---

## 2. Exact Mapping Across the 5 Target Modules

### Inventory (`vendor/odoo/addons/stock/views/res_config_settings_views.xml`)

| Core Setting (`upgrade_boolean`) | Current Asset in Repo | Action |
| :--- | :--- | :--- |
| `module_stock_barcode` | `zgil_stock_ext` (`barcode_app.js`, `barcode_app.xml`, `zgil_barcode_views.xml`, `location_barcode_report.xml`) | **Wire directly** to `zgil_stock_ext` barcode toggle + action button opening the Barcode App. |
| `module_quality_control` | `addons/third_party/quality_control_oca` + `quality_control_stock_oca` | **Wire directly** to `module_quality_control_oca` (remove `upgrade_boolean`). |
| `module_quality_control_worksheet` | Not needed with OCA quality | **Hide** from Settings. |
| `module_delivery_bpost`, `module_delivery_easypost`, `module_delivery_sendcloud`, `module_delivery_shiprocket`, `module_delivery_starshipit`, `module_delivery_envia` | Unused third-party carrier connectors | **Hide** from Settings (re-enable individually only if requested by a customer). |

### Accounting (`vendor/odoo/addons/account/views/res_config_settings_views.xml`)

| Core Setting (`upgrade_boolean`) | Current Asset in Repo | Action |
| :--- | :--- | :--- |
| `module_account_budget` | `zgil_budget` + `addons/third_party/om_account_budget` | **Wire directly** to `zgil_budget` / `module_om_account_budget`. |
| `module_account_reports` | `zgil_reporting`, `zgil_finance_ext`, `om_dynamic_reports`, `accounting_pdf_reports`, `mis_builder` | **Wire directly** to `zgil_reporting` / `om_dynamic_reports`. |
| `module_currency_rate_live` | `addons/third_party/om_currency_rate_update` | **Wire directly** to `module_om_currency_rate_update`. |
| `module_account_bank_statement_import_qif` | `addons/third_party/om_account_bank_statement_import` | **Wire directly** to `module_om_account_bank_statement_import`. |
| `module_account_batch_payment` | Not yet built | **Build clean-room (Phase 2)** in `zgil_finance_ext`. |
| `module_account_intrastat`, `module_account_sepa_direct_debit`, `module_account_iso20022`, `module_account_extract` | EU / Odoo-IAP specific | **Hide** from Settings. |

### Purchase (`vendor/odoo/addons/purchase/views/res_config_settings_views.xml`)

| Core Setting (`upgrade_boolean`) | Current Asset in Repo | Action |
| :--- | :--- | :--- |
| `module_account_3way_match` | Not yet built | **Build clean-room (Phase 2)** in `zgil_purchase_ext`. |

### POS (`vendor/odoo/addons/point_of_sale/views/res_config_settings_views.xml`)

| Core Setting (`upgrade_boolean`) | Current Asset in Repo | Action |
| :--- | :--- | :--- |
| `pos_module_pos_appointment` | Unused in retail plans | **Hide** from POS Settings. |

### Project (`vendor/odoo/addons/project/views/res_config_settings_views.xml`)

- No `upgrade_boolean` toggles in core Project Settings — already clean.

---

## 3. Features Depending on Accounting (`account`)

Reference for plan packaging and module selection:

- **Accounting (`account`):** Core invoicing, vendor bills, journal entries, taxes, fiscal positions, payments, reconciliation, bank statements, multi-currency, analytic accounting.
- **Purchase (`purchase` + `purchase_stock`):** Vendor bills from POs, 3-way matching, bill control policy, automated accruals, landed cost allocation, analytic cost tracking.
- **Inventory (`stock` + `stock_account` + `stock_landed_costs`):** Perpetual inventory valuation (FIFO / AVCO / Standard), stock interim/valuation journal entries, COGS entries, landed costs, adjustment accounting impact. *(Physical stock moves, transfers, reordering rules, lots/serials, and barcode scanning do **not** require Accounting.)*
- **POS (`point_of_sale`):** Session closing journal entries, invoicing from POS, tax calculation, payment method → journal mapping, cash rounding/differences, refunds, loyalty liability accounting.
- **Project (`project` + `project_account` + `project_stock_account` + `project_mrp_account`):** Project profitability dashboards, analytic linkage, bill/expense/PO cost rollups, billable timesheet invoicing (`sale_project`). *(Tasks, stages, Kanban, milestones, and internal timesheets do **not** require Accounting.)*

---

## 4. Phased Implementation Roadmap

### Phase 1 — Wire Existing Modules & Hide Unused Toggles
1. Update `res_config_settings_views.xml` in `vendor/odoo/addons/{stock,account,purchase,point_of_sale}` (and/or corresponding `zgil_*` view inheritances):
   - **Inventory:** Wire Barcode → `zgil_stock_ext` Barcode App; Quality Control → `module_quality_control_oca`; hide `quality_control_worksheet` and unused `delivery_*` connectors.
   - **Accounting:** Wire Budgets → `zgil_budget`; Financial Reports → `zgil_reporting` / `om_dynamic_reports`; Live Currency Rates → `module_om_currency_rate_update`; Bank Statement Import → `module_om_account_bank_statement_import`; hide `intrastat`, `sepa_direct_debit`, `iso20022`, `account_extract`.
   - **Purchase:** Temporarily keep `module_account_3way_match` hidden or pointed to Phase 2 feature flag.
   - **POS:** Hide `pos_module_pos_appointment`.
2. Commit core view changes to `Easora` (`easorar-19.0`) and bump `vendor/odoo` in `Easora1` (`feat/odoo-source-base`).

### Phase 2 — Build Clean-Room Jetsoft Features (LGPL-3, in `addons/shared/`)
1. **3-Way Matching (`zgil_purchase_ext`):**
   - Extend `res.company` / `res.config.settings` with enable toggle and qty/price tolerance settings.
   - Add `match_status` (`matched` / `mismatch` / `pending` / `override`) on vendor bills (`account.move`) comparing PO lines, received `stock.move` quantities, and billed quantities/prices.
   - Add hold/override approval action and unit tests.
   - Wire Purchase Settings checkbox directly to this toggle.
2. **Batch Payments (`zgil_finance_ext`):**
   - Add `zgil.batch.payment` model (batch ref, journal, payment type inbound/outbound, date, linked `account.payment` lines, total amount, state `draft`/`sent`/`reconciled`).
   - Add list/form views, sequence, security CSV, and unit tests.
   - Wire Accounting Settings checkbox directly to this toggle.

### Phase 3 — Build & Verify
1. Rebuild Docker images with the `easorar-*` names and `COPY --chown=odoo:odoo` speedup:
   ```powershell
   docker compose build easorar-base master-easorar easorar-tenant
   ```
2. Verify UI via headless Node.js Puppeteer scripts (`scratch/*.js`), capturing screenshots to the artifact directory:
   - Check Settings pages for **Inventory, Accounting, Purchase, POS, and Project**.
   - Confirm zero `UpgradeDialog` / Enterprise badges / external `odoo.com` links appear.
   - Confirm every visible toggle enables/opens its corresponding `zgil_*` or `third_party/` feature.
   - Confirm `/`, `/easorar`, `/web/login`, `/web/database/manager`, and `/odoo` → `/easorar` `301` redirect all behave correctly.
   - Confirm no remaining user-facing `Odoo` strings appear in dialogs, emails, or tracebacks.

---

## 5. Repository & Licensing Guardrails

- **No OEEL-1 modules** in `addons/shared/` or `addons/third_party/`.
- **Single source of truth:** `addons/third_party/` provides `om_*`, `accounting_pdf_reports`, `mis_builder`, and `quality_control*_oca`; `addons/shared/` holds only Jetsoft `zgil_*` and `saas_*` modules.
- **Core vs. theme separation:** `zgil_theme` handles design tokens, global layouts, and `zgil_home`; core routing, DB manager, webmanifest, error sanitization, and `to_buy` filtering live in `vendor/odoo` (`Easora` `easorar-19.0`).
- **Keep `Easora` upstream remote intact** (`upstream` → `https://github.com/odoo/odoo.git`) for pulling future 19.0 security fixes.
