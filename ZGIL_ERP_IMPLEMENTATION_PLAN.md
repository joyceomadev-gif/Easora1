# ZGIL ERP (Odoo 19 CE) — Master Implementation Plan & Progress Tracker

> **Purpose:** Authoritative implementation plan and live progress tracker for **ZGIL ERP (Odoo 19 Community Edition)**. Every sprint maps requirements across **(1) Odoo 19 CE OOB**, **(2) Third-Party (`om_*` / OCA / App Store)**, and **(3) Custom Built (`addons/shared/zgil_*`)**, with checkable exit gates.

---

## 1. Sprint Tracker Overview

| Phase | Sprint | Scope | Primary Deliverables | Status |
| :--- | :--- | :--- | :--- | :--- |
| **Pre-Work** | **Porting** | Odoo 19.0 Ports | 8 `18.0` modules ported & verified (`*_tier_validation`, `account_payment_partner`, `helpdesk_mgmt`, `quality_control*`) | **Done** |
| **Release 1** | **Sprint 0** | Platform, Image & Security Gates | `odoo-tenant:19.0` rebuild, lean templates, `socket-proxy`, `tenant_id` lock, backup cron, restore `--no-acl`, `om_*` tests | **Done** |
| **Release 1** | **Sprint 1** | Unified Approval Engine | `zgil_approval` (hooks, thresholds, history, SoD matrix, native tests) | **Done** |
| **Release 1** | **Sprint 2** | POS Core Controls | `zgil_pos_ext` R1 (analytic default, variance tolerance, strict reprint PIN, audit log, offline sync tour) | **Done** |
| **Release 1** | **Sprint 3** | Finance & `l10n_ng` Setup | `zgil_finance_ext` R1 (3-way match, analytic inheritance, valuation-vs-GL) + `l10n_ng` VAT/WHT/bank rec | **Done** |
| **Release 1** | **Sprint 4** | Stock, Purchase & Sales R1 | `zgil_stock_ext` R1 (`INV-05/18/34`), `zgil_purchase_ext` R1 (`PRC-01/03`), `zgil_sales_ext` R1 (`AR-04`, `POS-47`) | **Done** |
| **Release 1** | **Sprint 5** | R1 Integration & Pilot Gate | End-to-end automated cycle, Retail Core plan packaging, 1–2 invite-only pilot tenants | **Code & E2E Done (Pilot Ready)** |
| **Release 2** | **Sprint 6** | Budget & Commitments | `zgil_budget` (extending `om_account_budget` with precommitments, commitments, overrun policy) | **Done** |
| **Release 2** | **Sprint 7** | AP/AR & Procurement Depth | `account_payment_order`, `customer_statement`, `zgil_finance_ext` R2, `zgil_purchase_ext` R2, `zgil_sales_ext` R2 | **Done** |
| **Release 2** | **Sprint 8** | POS Depth, Stock & Reporting | `zgil_pos_ext` R2, POS reports (`POS-61, 73–80`), `zgil_stock_ext` R2 (`INV-20`), `zgil_reporting`, Warehouse Pro | **Code & Tests Done (Pilot Pending)** |
| **Release 3** | **Sprint 9** | Service Tier & R3 Extras | CRM config, `zgil_project_ext`, `zgil_timesheet_ext`, `helpdesk_mgmt`, `web_timeline`, R3 asset/ratio extras | **In Progress** |

---

## 2. Confirmed Architecture & Business Decisions

1. **Accounting Base (`om_account_accountant` v1.4.1):**
   - **Retail Core (R1):** Uses `om_dynamic_reports` + `accounting_pdf_reports` (`RPT-03/04`, `GL-15/16`, `AP-07`, `AR-06`) and `om_account_reconcile` + `om_account_bank_statement_import` (`CSH-03/04/05`, `GL-17`).
   - **Finance Pro (R2):** Adds `mis_builder`, `bi_sql_editor`, `report_xlsx`, `om_account_asset`, `om_account_budget`, `om_account_cash_forecast`, `om_account_followup`, `om_account_check_printing`, `om_currency_*`, `om_fiscal_year`, `om_recurring_payments`, `account_payment_order` (with mode/partner), and `customer_statement`.
   - **Excluded from 512 MiB Tenants:** `om_spreadsheet_account*`, `spreadsheet_dashboard*`, `hr_skills`, `hr_org_chart`, `iot_base`, `snailmail`.
2. **Self-Approval (`PRL-08`):** Handled strictly via **Odoo security group separation** — if a user belongs to the approver group, they can approve records (no `create_uid` code block or extra toggle).
3. **Configurable Thresholds & Modes:**
   - `INV-33` (Stock adjustment approval): Configurable value threshold (`0` = approve every adjustment).
   - `INV-16` (Internal transfer approval): Configurable via `tier.definition` (validates normally if no rule matches).
   - `AP-10` (Payment approval): Outgoing payments, configurable via `tier.definition` domains/metrics.
   - `POS-33` (Cash variance): Configurable tolerance (`0` = require reason for any non-zero difference).
   - `AP-02` (3-way match): Configurable company mode (`none` / `payment_hold` / `block_post`); services stay 2-way (Conflict C2).
   - `BUD-14` (Budget overrun): Configurable per budget line/header (`none` / `warn` / `approval` / `block`, Conflict C11).
4. **Strict Controls:**
   - `PRL-13` / `POS-72` (Receipt reprints): Block **all** cashier reprints without Manager PIN (`pos_hr`); log all reprints and price/discount overrides (measured in pilot; fallback = 1 reprint of last receipt).
   - `INV-05` (Warehouse access): **Strict** — empty `allowed_warehouse_ids` = zero warehouse access for non-admins (client admin exempt; tested against POS close, cron, and `sudo` flows).
   - `AR-04` / `POS-47` (Credit limit): Skip if `credit_limit == 0`; block SO confirm & online POS `Customer Account` above limit with Manager/Approval override path.
5. **Negative Stock (`INV-34`, `POS-40`):** Odoo 19 CE has zero native negative-stock controls. Keep **`au_restrict_negative_stock`** (`19.0.1.0.0`) and extend in `zgil_stock_ext` / `zgil_pos_ext` for internal transfers, online POS UI checks, and offline POS sync exemption (Conflict C3).
6. **Dropped / Replaced External Modules:** `stock_request` (→ OOB internal transfers + `zgil_approval`), `stock_barcodes` (→ OOB keyboard-wedge scanning), `hr_timesheet_sheet` & `hr_timesheet_task_required` (→ OOB `hr_timesheet` + `zgil_timesheet_ext`), `account_credit_control` (→ `om_account_followup`).
7. **Quality Control (`INV-10`):** `quality_control_oca` & `quality_control_stock_oca` sit in the optional **Warehouse Pro** tier; Retail Core uses native 3-step receipts + quarantine location.
8. **First Target Country:** **`l10n_ng` (Nigeria)** — drives CoA, WHT (`AP-14`, `TAX-04`), VAT reporting (`TAX-02/05`), and e-invoicing (`TAX-09`).
9. **Posting Integrity (`C1`):** Approvals apply only to manual journal entries (`move_type == 'entry'`); system-generated entries (POS, stock valuation, invoices, payments, depreciation) are never approval-gated.

---

## 3. Plan Tiers & Resource Limits

*Host baseline measured 2 Dec 2026 (3 CPUs, 5.9 GB RAM, 4 GB swap). Re-measure after `odoo-tenant:19.0` image rebuild.*

| Tier | Measured Peak (Current Image) | Runtime Limit | Modules Included |
| :--- | :--- | :--- | :--- |
| **A: Retail Core** | 297 MiB login / **323 MiB POS load** | **512 MiB / 0.5 CPU** (1–2 tills); **768 MiB / 1.0 CPU** (3+ tills) | `point_of_sale`, `pos_hr`, `pos_discount`, `loyalty`, `stock`, `stock_account`, `product_expiry`, `purchase`, `purchase_request`, `account`, `l10n_ng`, `accounting_pdf_reports`, `om_dynamic_reports`, `om_report_engine`, `om_account_reconcile`, `om_account_bank_statement_import`, 4 × `*_tier_validation`, `au_restrict_negative_stock`, `zgil_approval`, `zgil_pos_ext`, `zgil_finance_ext`, `zgil_stock_ext`, `zgil_purchase_ext`, `zgil_sales_ext` |
| **B: Finance Pro** | 355 MiB login (no POS load) | **1 GiB / 1.0 CPU** | Tier A + `om_account_asset`, `om_account_budget`, `zgil_budget`, `account_payment_order`, `account_payment_mode`, `account_payment_partner`, `om_account_followup`, `customer_statement`, `om_account_cash_forecast`, `om_account_check_printing`, `om_currency_rate_update`, `om_currency_revaluation`, `om_fiscal_year`, `om_recurring_payments`, `mis_builder`, `bi_sql_editor`, `report_xlsx`, `zgil_reporting` |
| **C: Warehouse Pro** | *Measure in Sprint 0* | **1 GiB / 1.0 CPU** (add-on) | `quality_control_oca`, `quality_control_stock_oca`, `stock_landed_costs`, discrepancy reports |
| **D: Service Tier** | 313 MiB login | **1 GiB / 1.0 CPU** | Tier A + `crm`, `sale_management`, `project`, `sale_project`, `hr_timesheet`, `sale_timesheet`, `web_timeline`, `helpdesk_mgmt`, `zgil_project_ext`, `zgil_timesheet_ext` |

---

## 4. Definition of Done (Every Module, Every Sprint)
- [ ] Native `TransactionCase` tests covering every claimed Requirement ID (plus HTTP tour tests for POS flows).
- [ ] Access rights & record rules tested per role (including tenant client admin and POS cashier).
- [ ] Audit trail verified: tracked fields (`DR-07`), secure posted entries, authorization history (`DR-06`).
- [ ] Versioned migration script + module catalog entry with tier assignment.
- [ ] Clean install on a cloned tier template DB under target container RAM limit (peak RAM recorded).
- [ ] Requirement register updated (status, tests, release).

---

## 5. Release 1: Retail Go-Live Core

### Sprint 0: Platform, Image & Security Gates
- [x] Port all 8 `18.0` third-party modules (`*_tier_validation`, `account_payment_partner`, `helpdesk_mgmt`, `quality_control_oca`, `quality_control_stock_oca`) to `19.0` and verify install (`74` modules loaded) + 28 unit tests passing.
- [x] Verify baseline host measurements: Retail Core POS load (323 MiB peak), client-admin warehouse creation, trigger protection, uid 1/3 lockdown, swap limit, in-tenant upgrade (24.8 s), backup (4 s) & restore (77 s).
- [x] **Rebuild `odoo-tenant:19.0` image** (`docker compose build odoo-tenant`) with all ported/third-party addons baked in; tiers A–D re-measured.
- [x] **Rebuild lean per-tier template DBs** in the install container (excluding `om_spreadsheet_account*`, `hr_skills`, `hr_org_chart`, `iot_base`, `snailmail`) with pre-generated asset bundles.
- [x] **Fix `saas-agent` Docker access:** Routed via `DOCKER_HOST=tcp://socket-proxy:2375`, removed `group_add: ["0"]` + direct `/var/run/docker.sock` mount from `docker-compose.yml`.
- [x] **Lock `saas.tenant.tenant_id`:** Read-only after creation (`readonly="id"` + `write()` guard in `saas_tenant.py`).
- [x] **Nightly backup & restore ownership fix:** `ir_cron_saas_nightly_backup` registered in `saas_master_cron.xml`; `--no-owner --no-acl` + privilege/default-privilege grants implemented in `zgil-platform/app/db_service.py`.
- [x] **Resource limits:** `docker/odoo.conf` (384/480 MiB), `docker_service.py` per-plan `--limit-memory-soft`/`--limit-memory-hard`, `INSTALL_MEMORY_LIMIT=768m`, and per-plan catalog limits configured.
- [x] **Functional tests & seed harness:** `om_*` functional tests, `scripts/seed_l10n_ng.py`, and `scripts/run_tests.ps1` verified.

### Sprint 1: Unified Approval Engine (`zgil_approval`)
- **Depends:** `base_tier_validation`, `account_move_tier_validation`, `purchase_tier_validation`, `sale_tier_validation`, `stock`, `account`, `purchase_request`

| Req ID | 1. Odoo 19 OOB | 2. Third-Party | 3. Custom Built (`zgil_approval`) |
| :--- | :--- | :--- | :--- |
| `PRL-08`, `DR-09` | Security groups (`res.groups`). | `base_tier_validation` group/user checks. | Group-based separation only (no `create_uid` code block) + SoD matrix data (`DR-09`). |
| `DR-06` | `mail.thread` chatter. | `tier.review` records. | Read-only **Authorization History** menu, list, and pivot views on `tier.review`. |
| `INV-16` | `stock.picking` (Internal Transfer). | `tier.validation` mixin. | Inherit `stock.picking`, gated only when `picking_type_code == 'internal'` and a `tier.definition` matches. |
| `INV-33` | `stock.quant.action_apply_inventory()`. | `tier.validation` mixin. | Gate inventory adjustments exceeding configurable value threshold (`0` = approve all). |
| `AP-10` | `account.payment.action_post()`. | `tier.validation` mixin. | Inherit `account.payment` (outgoing payments, configurable via `tier.definition` domains). |
| `PRC-02` | None. | `purchase_request` + `tier.validation`. | Hook `tier.validation` onto `purchase.request` (`to_approve → approved`). |
| `GL-03`, `AP-03`, `PRC-08`, `CRM-21` | 2-level PO approval. | `account_move_*`, `purchase_*`, `sale_*` tier validation. | Configure domains (`GL-03` strictly manual `move_type == 'entry'` only; never auto-postings). |

- **Exit Gate:**
  - [x] `TransactionCase` tests for every hook + bypass tests (`sudo`, mass actions, API) + read-only history verified (`7 tests, 0 failed, 0 error(s)` on Odoo 19.0).

### Sprint 2: POS Core Controls (`zgil_pos_ext` — R1)
- **Depends:** `point_of_sale`, `pos_hr`, `pos_discount`, `loyalty`, `stock_account`, `analytic`

| Req ID | 1. Odoo 19 OOB | 2. Third-Party | 3. Custom Built (`zgil_pos_ext`) |
| :--- | :--- | :--- | :--- |
| `POS-02` | POS Config links warehouse op type. | None. | Default `analytic_distribution` (Branch plan) on `pos.config` → `pos.order` → closing journal items. |
| `POS-33` | `pos.session` posts cash difference. | None. | Configurable `zgil_variance_tolerance` (`0` = any difference); require `zgil_variance_reason` above tolerance. |
| `POS-72`, `PRL-13`, `PRL-05` | Paid orders immutable; `pos_hr` PIN. | None. | Block **all** cashier reprints without Manager PIN; log reprints & overrides in `zgil.pos.audit.log`; verify order delete lockdown. |
| `POS-23`, `POS-68`, `PRL-12`, `POS-62` | Draft orders, IndexedDB offline, ESC/POS. | Optional local print proxy for USB. | Draft check at session close; offline sync benchmark on 512 MiB; single-posting test on sync retries; document cloud printer path. |

- **Exit Gate:**
  - [x] HTTP tour & `TransactionCase` tests covering cash/card/split sale, refund, session close with variance, audit RPC, and offline sync retry (`10 tests, 0 failed, 0 error(s)` on Odoo 19.0).

### Sprint 3: Finance & `l10n_ng` Accounting Configuration (`zgil_finance_ext` — R1)
- **Depends:** `account`, `l10n_ng`, `purchase_stock`, `point_of_sale`, `om_dynamic_reports`, `accounting_pdf_reports`, `om_account_reconcile`, `om_account_bank_statement_import`

| Req ID | 1. Odoo 19 OOB | 2. Third-Party | 3. Custom Built (`zgil_finance_ext`) |
| :--- | :--- | :--- | :--- |
| `AP-02` | 2.5-way receipt qty control. | None. | 3-way match variance flag on stockable bills (services 2-way) + configurable company mode (`none` / `payment_hold` / `block_post`). |
| `ANA-09`, `INT-07` | SO→Inv & PO→Bill inheritance. | `om_dynamic_reports`. | Propagate branch analytic onto stock valuation moves & POS closing entries; Valuation-vs-GL reconciliation report. |
| `GL-*`, `AP-14`, `TAX-02/05`, `RPT-03/04`, `CSH-03/05` | `l10n_ng` CoA, lock dates, secure entries (`DR-07`). | `om_dynamic_reports`, `accounting_pdf_reports`, `om_account_reconcile`, `om_account_bank_statement_import`. | Configure `l10n_ng` VAT, WHT (incl. credit notes & part payments), bank rec models; document exact report mapping (`RPT-03/04`, `GL-15/16`, `AP-07`, `AR-06`). |

- **Exit Gate:**
  - [x] `l10n_ng` finance checklist green on seed company; inventory valuation reconciles 100% to GL (`6 tests, 0 failed, 0 error(s)` on Odoo 19.0).

### Sprint 4: Stock, Purchase & Sales Controls (`zgil_stock_ext`, `zgil_purchase_ext`, `zgil_sales_ext` — R1)
- **Depends:** `stock`, `au_restrict_negative_stock`, `purchase_request`, `sale_management`, `point_of_sale`

| Req ID | 1. Odoo 19 OOB | 2. Third-Party | 3. Custom Built |
| :--- | :--- | :--- | :--- |
| `INV-05` | Multi-warehouse/locations. | None. | **`zgil_stock_ext`:** Strict `allowed_warehouse_ids` on `res.users` + `ir.rule` (empty = zero access; client admin exempt); tested under POS close, cron, `sudo`. |
| `INV-18` | Transit location moves. | None. | **`zgil_stock_ext`:** Goods-in-Transit list/report filtering `usage == 'transit'`. |
| `INV-34`, `POS-40` | None in CE. | `au_restrict_negative_stock`. | **`zgil_stock_ext`:** Extend to internal transfers + exempt synced offline POS moves from crashing `_action_done()` (log exception per C3). |
| `PRC-01`, `PRC-03` | Product forecast qty. | `purchase_request`. | **`zgil_purchase_ext`:** Per-warehouse availability warning on `purchase.request.line`. |
| `AR-03`, `AR-04`, `POS-47` | Partner `credit_limit` warning. | None. | **`zgil_sales_ext`:** Single `_check_credit_limit()` (skipped when `0`) blocking SO confirm & online POS `Customer Account` with Manager/Approval override. |

- **Exit Gate:**
  - [x] Role/record-rule matrix green; zero cross-warehouse data leaks (`zgil_stock_ext` 6 tests, `zgil_purchase_ext` 3 tests, `zgil_sales_ext` 5 tests — `0 failed, 0 error(s)` on Odoo 19.0).

### Sprint 5: Release 1 Integration & Pilot Gate
- [x] Full end-to-end automated cycle on `l10n_ng` seed company (`scripts/test_r1_retail_cycle.py` → `R1_E2E_ALL_PASSED`: Requisition → Approval → PO → Receipt → 3-Way Bill → Payment Approval → POS Sale → Session Close → Valuation-vs-GL 0.00 variance → Dynamic Reports → Security/SoD).
- [x] Package **Retail Core** plan (`docker/Dockerfile.tenant` + `scripts/seed_template_db.py`), template DB, and security/SoD review.
- [ ] Run invite-only pilot (1–2 tenants) measuring checkout latency under reprint PIN, session close time, peak RAM, error rate, and approval turnaround. **Gate:** Zero open criticals before general rollout.

---

## 6. Release 2: Finance Depth, Budgets & Advanced Controls

### Sprint 6: Budget Engine & Commitments (`zgil_budget` — Finance Pro)
- **Depends:** `om_account_budget`, `purchase_request`, `purchase`, `account`, `analytic`, `zgil_approval`

| Req ID | 1. Odoo 19 OOB | 2. Third-Party | 3. Custom Built (`zgil_budget`) |
| :--- | :--- | :--- | :--- |
| `BUD-01..05, 12, 15` | Analytic plans. | `om_account_budget`, `mis_builder`. | Extend `crossovered.budget` with `budget_type` (CAPEX/OPEX) and `project_id` (`BUD-03`). *(Fallback to lean ZGIL model if Sprint 0 tests fail.)* |
| `BUD-07`, `BUD-09` | None. | `zgil_approval`. | Hook `tier.validation` on `crossovered.budget` and `zgil.budget.transfer`. |
| `BUD-10`, `BUD-11`, `PRC-04`, `INT-01` | None. | `purchase_request`. | Compute `precommitted_amount` (approved requisitions) & `committed_amount` (confirmed POs), releasing cleanly on PO confirm / bill post (Conflict C11). |
| `BUD-13`, `BUD-14` | None. | None. | `available = planned - precommitted - committed - practical`; per-line `overrun_policy` (`none` / `warn` / `approval` / `block`). |

- **Exit Gate:**
  - [x] Commitment counted once across requisition → PO → bill; all 4 overrun modes tested (`5 tests, 0 failed, 0 error(s)` on Odoo 19.0).

### Sprint 7: AP/AR & Procurement Depth (Finance Pro)
- **Depends:** `account_payment_order`, `account_payment_mode`, `account_payment_partner`, `customer_statement`, `om_account_asset`, `om_account_cash_forecast`, `om_account_check_printing`, `om_account_followup`
- [x] **Payments & Statements (`AP-09..11`, `AR-09`, `AP-16`):** `account_payment_order` integrated with `zgil_payment_order_approval` (tier approval verified); `customer_statement` installed in Finance Pro.
- [x] **`zgil_finance_ext` R2:** 3-way tolerance % (`AP-04`), PO link on supplier advances (`AP-12`), Nigerian WHT certificates (`TAX-04`).
- [x] **`zgil_purchase_ext` R2:** Confirmed PO revision lock + re-approval (`PRC-09`), mandatory cancel reason (`PRC-10`), supplier scorecard (`PRC-07`), outstanding PO view (`PRC-12`), delivery schedule / split note (`PRC-15`).
- [x] **`zgil_sales_ext` R2:** Credit-override approval (`AR-05`), quote discount tiers (`CRM-21`, active by default).
- [x] **Verification:** `zgil_finance_ext` (`5 tests`), `zgil_payment_order_approval` (`3 tests`), `zgil_purchase_ext` (`5 tests`), `zgil_sales_ext` (`5 tests`) plus `/review` probes — `0 failed, 0 error(s)` on Odoo 19.0.

### Sprint 8: POS Depth, Stock Discrepancy & Reporting
- [x] **`zgil_pos_ext` R2:** Role-based discount caps (`POS-18`, default 10%), supervisor approval above variance threshold (`POS-34`), expired-lot block (`POS-42`, default on), online negative-stock block (`POS-40`, default on), offline sync failure monitor (`POS-69`), override/refund/cancel/variance audit log (`POS-71`) — `22 tests, 0 failed, 0 error(s)`.
- [x] **POS Reports (`POS-61`, `POS-73..80`):** Daily sales summary (`zgil.pos.daily.summary`) and analysis by outlet, terminal, cashier, and payment method.
- [x] **`zgil_stock_ext` R2:** Transfer discrepancy reasons (`short` / `over` / `damaged`) & report (`INV-20`), surplus warehouse suggestion (`INV-26`) — `13 tests, 0 failed, 0 error(s)`.
- [x] **`zgil_reporting`:** Stock ageing SQL view (`INV-35`), consolidated cash position (`CSH-12`), management KPI dashboard (`RPT-20`), and financial ratios (`RPT-17`) on `mis_builder` + `bi_sql_editor` (no spreadsheet modules) — `4 tests, 0 failed, 0 error(s)`.
- [x] **Warehouse Pro Tier (`PLAN-WAREHOUSE`):** Packaged `quality_control_oca` & `quality_control_stock_oca` (`INV-10`) + `stock_landed_costs` + `zgil_reporting`.
- [x] **Release 2 Gate:** Provisioned `PLAN-RETAIL` (`t_de10a08535b5`, 8/8 ZGIL modules) and `PLAN-FINANCE` (`t_80dce5c984cb`, 11/11 ZGIL modules) tenants via `saas_master` -> `saas-agent`.

---

## 7. Release 3: Optional Service Tier & Nice-to-Have

### Sprint 9: Service Tier & R3 Extras
- [x] **CRM Config (`zgil_project_ext`):** BANT qualification fields (`CRM-05`), salesperson target (`CRM-41/43`).
- [x] **`zgil_project_ext`:** Sequence numbering (`PRJ-03`), EAC cost forecasting (`PRJ-25`), change request + `zgil_approval` (`PRJ-35`), closure checklist (`PRJ-39`) — `5 tests, 0 failed, 0 error(s)`.
- [x] **`zgil_timesheet_ext`:** States, submit/approve/reject/lock/reopen with reason (`TS-03, 15..21, 23, 41`), mandatory task (`TSR-03`), working-hour limits (`TSR-05`), weekend/holiday flag (`TS-25`), submission deadline (`TSR-07`), approved-only billing (`TSR-10`) — `5 tests, 0 failed, 0 error(s)`.
- [x] **Third-Party R3:** `helpdesk_mgmt` (`CRM-32`), `web_timeline` (`PRJ-17`).
- [x] **R3 Extras:** `zgil_asset_ext` asset transfer log & physical tick-list (`FA-10`, `FA-13`, `3 tests`), surplus-warehouse suggestion (`INV-26`), `zgil_reporting` financial ratios (`RPT-17`), budget versions (`BUD-06`).

---

## 7A. Retail Core Pilot DoD & Quick-Start (`F-M6`, `F-m6`)

### Pilot Definition of Done (Nigeria `l10n_ng`)
- **Target Scope:** 1 `PLAN-RETAIL` tenant (`512 MiB / 0.5 CPU`), Nigeria (`l10n_ng`, NGN), 1–2 POS tills, 1 warehouse, 1 POS Manager, 1 POS Cashier, seeded with storable and batch/expiry-tracked products.
- **Measured Pilot Benchmarks (9 Dec 2026 on `tenant-t_de10a08535b5`, recorded in `docs/benchmarks/pilot-benchmark.md` via `scripts/benchmark_pilot.py`):**
  - **Container RAM (512 MiB limit):** `134MiB / 512MiB` (`26.17%`) (`PLAN-FINANCE` `tenant-t_80dce5c984cb`: `138.4MiB / 1GiB`, `13.52%`)
  - **POS Checkout Latency (`sync_from_ui`):** `488.6 ms`
  - **POS Session Close (`action_pos_session_closing_control`):** `2120.9 ms`
- **Audit Trail Verification:** `scripts/test_audit_trace.py` traces Purchase, Sales, and POS Sale/Refund/Variance end-to-end to GL (`account.move.line`) and `zgil.pos.audit.log`.

### Pilot User Quick-Start & Known Limitations
- **POS Cashier:** Apply discounts up to `10%` (`zgil_max_cashier_discount_pct`); discounts above `10%`, unit price changes, refund price changes, and receipt reprints require a POS Manager PIN. Online zero-stock and expired-lot sales are blocked by default (`POS-40`, `POS-42`); offline orders are exempt and monitored under *POS -> Reporting -> Offline Sync Monitor*.
- **POS Manager:** Approve discounts/prices/reprints via Manager PIN; close sessions with cash variances above `zgil_supervisor_variance_limit` via *Approve Cash Variance* (`action_approve_cash_variance`). Note: POS Managers may self-approve their own overrides.
- **Known Limitations:** `zgil_reporting` uses SQL views + `mis_builder`/`bi_sql_editor` (spreadsheet modules `om_spreadsheet_account*` are intentionally excluded). Browser-level POS UI prompts are covered by `HttpCase` + JS patches; live interactive POS UI testing requires Puppeteer per project rules.

---

## 8. Top Risks & Mitigations

| Risk | Mitigation |
| :--- | :--- |
| **CPU saturation at 0.5 CPU (3+ tills)** | Tier Retail Core by till count (768 MiB / 1.0 CPU for 3+ tills); use offline POS mode. |
| **Image stale vs repo addons** | Rebuild `odoo-tenant:19.0` and re-measure Tiers A–D in Sprint 0 before Sprint 1. |
| **`saas-agent` Docker socket bypass** | Route through `socket-proxy` and drop `group_add: ["0"]` + direct socket mount in Sprint 0. |
| **No nightly backups / restore ACL leak** | Schedule backup cron with retention; pass `--no-owner --no-acl` + privilege grants in `restore_database()`. |
| **Host capacity (~8 small tenants)** | Treat current host as pilot-only; size prod and add PostgreSQL pooler before ~20 tenants. |
| **Warehouse rules breaking POS/cron** | Explicit client-admin exemption + full Sprint 4 record-rule matrix. |
| **Duplicate GL postings on offline POS retry** | Explicit offline retry/failure tests in Sprint 2 (`PRL-12`). |
| **`om_account_budget` 19.0 edge cases** | Run functional tests in Sprint 0; fallback to lean `zgil_budget` model if needed. |
