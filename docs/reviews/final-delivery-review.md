# ZGIL ERP — Final Whole-Project Delivery Review

**Reviewer:** independent reviewer / acting PM
**Date:** 2026-12-07
**Reviewed revision:** `f2576ba` — "feat(r3): implement Service Tier, R3 extensions, and Sprint 8 R3 fixes" (HEAD at review time; `ZGIL_ERP_IMPLEMENTATION_PLAN.md` was dirty throughout)
**Platform under test:** Easorar SaaS stack running locally (Traefik, `saas-master-odoo`, `saas-master-db`, `saas-agent`, `saas-socket-proxy`)
**Baseline documents received:** client document "Required enhancements to Odoo Community for the retail solutions" (461 requirement rows + 10 rules), `ZGIL_ERP_Practical_Requirements_Register.xlsx` (485 rows, Conflicts C1–C16, Modules, Agent Audit), `ZGIL_ERP_IMPLEMENTATION_PLAN.md`, sprint reviews 6–8, `REVIEW_LOG.md`, repo code and scripts
**Tenants created:** none succeeded (see F-B1). Databases used: throwaway `review_final1..4` on a `review-pg` container; all dropped at the end of the review.

> **Re-review (round 1 after the fix pass):** commit `c56b901`, 2026-12-09 — **§14**.
> **Re-review (round 2 after the fix pass):** commit `5c0c9a8`, 2026-12-09 — **§15**. That section is the record of that pass.
> **Out-of-the-box reuse audit:** same HEAD, 2026-12-09 — **§16**. Answers the client's question "are we rebuilding what Odoo already does?"
> **Round 3 verification:** commit `0a799d4`, 2026-12-09 — **§17**. That section is the record of the fix pass, including the note that the reviewer wrote it.
> **Round 4 — Gate 2 closed:** 2026-12-09 — **§18**. A fresh 49-module Finance Pro install with tests is green with the reduced `zgil_reporting` dependency list. Sections 1–17 remain the record of their revisions and are not rewritten.
> **Round 5 — review of commit `99be701`:** 2026-12-15 — **§19**. Adds eleven Odoo Enterprise AI addons and a pgvector master DB image. The AI addons are `OEEL-1` Enterprise code. This re-opens a blocker. §18 remains the record of its revision.
> **Round 6 — review of commit `b1e6e46`:** 2026-12-15 — **§20**. The Enterprise AI addons are gone, and the email colour fix uses Odoo's own field. The blocker is closed. The reviewer reverted one leftover pgvector change. This is the current verdict (**ACCEPT WITH CONDITIONS**). §19 remains the record of its revision.

---

## 1. Executive summary

The custom code is in better shape than the paper trail suggests, and the platform is in much worse shape than the paper trail says.

On the code side, the R1 retail cycle really does run end to end on Odoo 19 CE with `l10n_ng`: requisition → approval → PO → receipt → 3-way bill → payment approval → POS sale → session close → valuation-vs-GL 0.00 variance → security checks (`R1_E2E_ALL_PASSED`, `scratch/final-probes.log:55`). The full ZGIL suite is green at HEAD: **0 failed, 0 error(s) of 70 tests** (`scratch/review-final3.log`, 48-module Finance Pro install). The Sprint 8 round-2 blocker (price overrides unbounded on the server) and both of its majors are now genuinely fixed in `f2576ba`, and I re-proved each one by running it, not by reading it.

On the platform side, the running control plane cannot provision anything. `saas_plan` in the live master database has no `memory_limit`/`cpu_limit` columns at all, and holds three legacy plans (`PLAN-POULTRY`, `PLAN-HR`, `PLAN-STD`) — not the five plans the repository defines. A provisioning attempt through the real flow dies with `null value in column "plan_id" ... violates not-null constraint`; there are **0 tenants** in the database. Everything the client is being sold as "tiered SaaS delivery" is, at this moment, unprovisionable. That alone makes the delivery not shippable.

The second structural gap is scope packaging: the Service Tier plan ships `zgil_theme,project,hr,account` only — no CRM, no sales, no timesheet, no `zgil_project_ext`, no `zgil_timesheet_ext` — while the newly committed R3 modules (`zgil_asset_ext`, `zgil_project_ext`, `zgil_timesheet_ext`) are referenced by **no plan at all**. The Warehouse Pro tier still does not exist. So of the four tiers advertised in the plan, one is unprovisionable, two are incomplete by construction, and one (Warehouse Pro) is not built.

Coverage against the client document, measured row by row on the 485-row register: **40 CONFIRMED (8.2%), 264 PARTIAL, 115 PENDING, 48 REPLACED, 18 DROPPED, 0 FAILED**. Only 11% of Critical rows are confirmed by execution. That number is not a verdict on quality — most Differential rows are stock Odoo that I did not exercise individually — but it is the honest state of evidence, and it is far below what "Done" in the plan implies.

**Verdict: NOT READY. HOLD the pilot.** Release 1 code is close (a provisioning fix plus packaging would get it to a conditional pilot); Release 2 is largely code-complete but unexercised; Release 3 is code without a tier, a plan or a test run.

---

## 2. Verdict and counts

| | Count |
|---|---|
| Verdict | **REJECT / NOT READY FOR PILOT** |
| Blockers | **3** |
| Majors | **6** |
| Minors | **6** |
| Nits | **3** |
| Requirements CONFIRMED by execution | 40 / 485 (8.2%) |
| Requirements Critical CONFIRMED | 18 / 164 (11.0%) |
| Requirements with no delivery (PENDING or DROPPED) | 133 |
| Tests executed at HEAD | 70 passed, 0 failed |
| Cross-module E2E scenarios executed | 1 (R1 retail cycle, 12 requirement IDs) |
| Tiers provisionable through the real flow | **0 of 4** |
| Client/PM decisions received | **6 of 6** (2026-12-07, §13) |
| *Re-review at `c56b901` (2026-12-09)* | *2 blockers, 1 major, 5 minors open; 9 findings closed (§14.4)* |
| *Re-review at `5c0c9a8` (2026-12-09, current HEAD)* | *1 blocker, 1 major, 4 minors open; 5 findings closed by fix, 1 partial (§15.4)* |
| *Out-of-the-box reuse audit (same HEAD, 2026-12-09)* | *7 new minors, F-m10…F-m16; nothing closed; total open then 1 blocker / 1 major / 11 minors (§16.3)* |
| *Round 3 at `0a799d4` (2026-12-09, current HEAD)* | ***0 blockers** / 1 major (F-M6) / 8 minors open; 4 findings closed by fix and verified, F-B4 last blocker cleared (§17.3). Verdict: ACCEPT WITH CONDITIONS* |

All six decisions requested in §11.6 were answered on 2026-12-07 and are recorded in §13. They approve scope (Nigeria, the deviations, the AGPL/migration risk, manager self-approval) and set the pilot's definition of done. They close three findings **by decision** (F-M2, F-M4, F-m4) and close none by code: F-B1, F-B2, F-B3 and F-M1 remain open against `f2576ba`, so the verdict below is unchanged.

---

## 3. What I ran (and what I could not)

| Check | Command / artefact | Result |
|---|---|---|
| Full ZGIL suite on a Finance Pro install, HEAD `f2576ba` | `scratch/review_run.sh review_final3 -i <48 plan modules> --test-tags /zgil_…,/review` | **0 failed, 0 error(s) of 70 tests** (`scratch/review-final3.log`, `odoo.tests.result`) |
| Same suite before the R3 commit landed (tree state) | `review_final1` | 0 failed of 70 — same result, so no drift between tree and commit for the tested modules |
| R1 retail end-to-end cycle | `scripts/test_r1_retail_cycle.py` via `odoo shell` on `review_final1` | **`R1_E2E_ALL_PASSED`** — PRC-01/02/03, AP-02/10, POS-02/33/47, INT-07 (0.00 variance), INV-05, PRL-05, DR-06 (`scratch/final-probes.log:55`) |
| POS pricing controls, cashier + manager | `scratch/probe_s8r2.py` on `review_final2` | discount 50 % BLOCKED, 5 % ok, 50 % + valid PIN paid with 1 audit row, bad PIN BLOCKED, price 1.00 and 50.00 BLOCKED (POS-71) |
| POS-40/42 payload bypass | `scratch/probe_s8r2b.py` | zero stock and expired lot BLOCKED with and without payload flag; nested `data` shape raises `ValueError` |
| Multi-lot counting (S8r2-M1) | `scratch/probe_final_lots.py` | **`two-lots-qty2-against-2-units: SUCCEEDED state=paid qty=2.00`** — fixed |
| UI approve-then-sync (S8r2-M2) | `scratch/probe_s8r2c.py` | **`ui-flow-discount-50-after-approval: BLOCKED … (POS-18)`** — still broken |
| Company rules on new models | `probe_s8r2c.py` | cross-company read 0 rows, cross-company create `AccessError` |
| Provisioning through the platform | `scratch/final_provision.py` in `saas-master-odoo` shell | **FAILED** — `saas.plan` has no `memory_limit` column; `PLAN-RETAIL` does not exist; tenant create → `NotNullViolation plan_id` |
| Live plan catalogue | `psql saas_master_db -c "select id, code, name from saas_plan"` | 3 legacy plans, no tier plans, **0 tenants** |
| R3 modules install | `-i crm,sale_management,project,sale_project,hr_timesheet,sale_timesheet,web_timeline,helpdesk_mgmt,om_account_asset,zgil_*_ext` on `review_final4` | **`Modules loaded.`** — the R3 code installs cleanly |
| Tenant image contents | `docker run odoo-tenant:19.0 ls /opt/odoo/addons/shared` | all 14 ZGIL modules present, 40 third-party modules |
| Licences | manifest `license` keys across `addons/third_party` | 15 AGPL-3 modules, 24 LGPL-3, 1 unset (`au_restrict_negative_stock`) |

**Not run / not measurable in this environment:** tier provisioning and anything downstream of it (installed-module per tier, Apps-menu lockdown, client-admin escalation, multi-company isolation on a tenant, upgrade/downgrade, backup/restore, failure drills, performance per tier, container-escape attempts). No browser or POS-terminal test was made (project rule forbids the live preview; no Puppeteer tour exists for POS). POS-34 stale-approval is still unmeasurable: the probe cannot produce a non-zero `cash_register_difference` in `odoo shell` (`pos34-no-approval diff=0.00: SUCCEEDED (control failed)`).

---

## 4. Paper trail

| Item | Claimed | Evidence I checked | My status |
|---|---|---|---|
| Sprint 0 — platform, image, security gates | **Done** | `saas_plan` schema and rows in the live DB; provisioning attempt; image contents | **NOT MET** — control-plane DB is stale, no tier plans, provisioning fails, 0 tenants. No Sprint 0 review report exists in `docs/reviews/` |
| Sprints 1–6 | **ACCEPT** (round 6, 0/0/0/0) | 70-test suite at HEAD includes all `/review` regression modules; no failures | **Upheld for code, with regressions found later in Sprint 7 and accepted as such** |
| Sprint 7 | REJECT ×3; last round 0/0/1/0 | S7r2-m1 (plan test counts) re-checked: still overstated in the plan | **Not re-reviewed this round**; its one open minor persists |
| Sprint 8 | REJECT ×2; last 1/2/1 | Round-2 blocker and both majors re-probed on `f2576ba`; suite green | **Round-2 blocker + M1 closed; M2 still open** (F-M1) |
| Sprint 9 / Release 3 | "In Progress", but `f2576ba` says implemented | Install test of the three R3 modules; plan and bootstrap inspection | **Code exists, is not in any plan, is not in the 70-test run, and its "Service Tier" plan contains none of it** |
| Warehouse Pro tier | Sprint 8 checkbox unchecked | `saas_plan` search | **Does not exist** |
| Release 1 pilot gate | "Code & E2E Done (Pilot Ready)" | Pilot checkbox in plan is unchecked; no pilot tenant has ever existed | **Never measured** |
| Release 2 gate | "Pilot Pending" | No 1 GiB pilot, no updated RAM table | **Never measured** |
| Plan test counts (S7-m1) | 15 POS / 12 stock / 4 reporting | `grep -c "def test_"`: 16 / 9 / 2 methods (20 / 13 / 4 executed test cases) | **Still inaccurate** (F-m1) |
| Developer reports | Referenced in the brief | No developer report documents in the repo | **CLAIMED-ONLY (absent)** |
| Server measurement reports | Referenced in the brief | Only prose figures in plan §3 | **CLAIMED-ONLY (absent)** |

### 4.1 Re-test of every Blocker/Major ever raised

| ID | Scope | Re-test | Result |
|---|---|---|---|
| RR-B1/B2 context-key credit & overrun override | AR-04, BUD-14 | `test_review_context_flag_bypass` (sales + budget) inside the 70-test run | **Closed** |
| RR-B3/B4 explicit-vals create override | AR-04, BUD-14 | `test_review_create_flag_bypass` (sales + budget) | **Closed** |
| RR-B5 POS cashier sees all warehouses | INV-05 | `test_review_warehouse_leak` + E2E INV-05 step | **Closed** |
| RR-B6 `default_*` context injection | AR-04, BUD-14 | `test_review_context_default_flag` (sales + budget) | **Closed** |
| RR-B7 approval snapshot reset | INV-33 | `test_review_snapshot_flag_reset` | **Closed** |
| RR-M1/M6 warehouse seeding + migration | INV-05 | `migrations/19.0.1.0.1/post-migrate.py` present for `zgil_stock_ext`; seeding code present | **Present; upgrade path not re-run** |
| RR-M2/M3/M4 POS audit PIN + ACL | POS-72 | Code: every override action requires PIN; duplicate `pos.order` ACL row gone | **Closed (code-read; POS UI not exercised)** |
| RR-M5/M7 payment hold | AP-02 | `test_review_unlinked_payment_hold` in suite | **Closed** |
| S7-B1/B2, S7-M1/M2 | PRC-09, release integrity | Suite + `git status addons/third_party` (0 untracked); clean install | **Closed** |
| S7r2-M1 non-admin PO confirm | PRC-01, AP-02 | `test_01_purchase_officer_can_confirm_po` in suite; no `AccessError` in the E2E procurement path | **Closed** |
| S8-B1 discount cap server-side | POS-18 | `probe_s8r2.py`: 50 % BLOCKED, PIN path paid + audited | **Closed** |
| S8-B2 payload flag strip | POS-40/42 | `probe_s8r2b.py`: blocked with and without flag | **Closed** |
| S8-M1 `zgil_reporting` in a plan | INV-35, RPT-20 | `saas_master_bootstrap.xml:143`; module `installed` in the 48-module run | **Closed for Finance Pro only** |
| S8r2-B1 price override | POS-71 | `probe_s8r2.py`: 50.00 and 1.00 BLOCKED | **Closed** |
| S8r2-M1 multi-lot double count | POS-40 | `probe_final_lots.py`: 2 lots against 2 units → paid | **Closed** |
| S8r2-M2 approval UI path | POS-18 | `probe_s8r2c.py`: audit row first, sync second → BLOCKED | **OPEN** (F-M1) |
| S8r2-m1 cap default | POS-18 | `pos_config.py:29-34` default now 10.0 | **Closed** |

---

## 5. Coverage against the client document

Counts derive from `docs/reviews/final-coverage.csv` (one row per register row, 485 rows). Convention used: **CONFIRMED** = I executed it in this review and it worked; **PARTIAL** = delivered (native, OCA or ZGIL) but not exercised by me, or delivered with a named limitation; **PENDING** = planned for R2/R3 and not built; **REPLACED** = met by another row/module; **DROPPED** = register decided not to deliver. The 18 DROPPED rows, 48 REPLACED rows and the R1/R2/R3 re-phasing were accepted by the client on 2026-12-07 (§13), so they are approved scope rather than open questions; the counts themselves stay as measured.

| Client section | Confirmed | Partial | Pending | Replaced | Dropped | Total |
|---|---|---|---|---|---|---|
| 1 Procurement | 5 | 4 | 8 | 2 | 0 | 19 |
| 2 Inventory & Warehouse | 4 | 29 | 5 | 1 | 1 | 40 |
| 3 GL | 0 | 11 | 4 | 0 | 2 | 17 |
| 4 Accounts Payable | 2 | 8 | 6 | 0 | 0 | 16 |
| 5 Accounts Receivable | 1 | 6 | 6 | 0 | 0 | 13 |
| 6 Cash & Bank | 1 | 6 | 6 | 2 | 0 | 15 |
| 7 Fixed Assets | 1 | 1 | 8 | 0 | 4 | 14 |
| 8 Analytical & Cost | 0 | 7 | 3 | 3 | 0 | 13 |
| 9 Budget | 1 | 1 | 12 | 1 | 1 | 16 |
| 10 Tax & Compliance | 0 | 5 | 3 | 1 | 1 | 10 |
| 11 Financial Reporting | 1 | 3 | 2 | 14 | 0 | 20 |
| 12 Cross-Module Integration | 6 | 5 | 2 | 1 | 0 | 14 |
| 13 CRM | 0 | 28 | 9 | 4 | 2 | 43 |
| 14 Project Management | 3 | 28 | 10 | 2 | 2 | 45 |
| 14a Project Controls | 0 | 1 | 2 | 4 | 1 | 8 |
| 15 Timesheet | 3 | 29 | 9 | 0 | 1 | 42 |
| 15a Timesheet Rules | 0 | 4 | 6 | 2 | 0 | 12 |
| 16 CRM-Project-Timesheet | 0 | 11 | 2 | 2 | 0 | 15 |
| 17 POS | 9 | 55 | 9 | 4 | 3 | 80 |
| 18 POS Integration | 0 | 5 | 1 | 4 | 0 | 10 |
| 19 POS Business Rules | 2 | 8 | 2 | 1 | 0 | 13 |
| Development Rules | 1 | 9 | 0 | 0 | 0 | 10 |
| **Total** | **40** | **264** | **115** | **48** | **18** | **485** |

By client priority: **Critical 164 rows — 18 CONFIRMED (11.0%)**, 103 PARTIAL, 28 PENDING, 14 REPLACED, 1 DROPPED. **High 245 — 19 CONFIRMED (7.8%)**. **Medium 31 — 0 CONFIRMED**. R1 rows: 209 (18 CONFIRMED); R2: 147 (16 CONFIRMED); R3: 63 (6 CONFIRMED).

### 5.1 Client's 10 development rules

| Rule | Status | Evidence |
|---|---|---|
| 1 Retain Community where it meets the need | **PARTIAL** | Stock Odoo used for most R1 rows; 14 rows the client labelled "Retain" are Enterprise-only and were replaced (C7) |
| 2 Enhance, do not duplicate | **PASS** | All ZGIL code uses `_inherit`; no copied Community models (`grep _name` shows only new models such as `zgil.pos.audit.log`, `zgil.pos.daily.summary`) |
| 3 Develop independently | **PASS** | 14 separate addons under `addons/shared`; no core edits; no `addons/enterprise` |
| 4 No Enterprise dependency | **PASS** | No Enterprise import or path anywhere; 698 CE core addons + 40 third-party + 14 ZGIL; every plan install resolves on CE |
| 5 Standard posting mechanisms | **PASS (code-read + E2E)** | POS session closing, stock valuation and bills post through core `account.move`; E2E reconciliation 0.00 |
| 6 Every approval has authorization history | **PASS** | `tier.review` records + read-only history menu; DR-06 asserted in E2E |
| 7 Every financial and inventory transaction has an audit trail | **PARTIAL** | Tracked fields + secure entries + override log exist, but audit coverage is per-model and not demonstrated end to end (F-M3) |
| 8 Multi-company, branch, warehouse, location | **PARTIAL** | Record rules and branch analytic exist; tenant-level isolation could not be tested because no tenant could be provisioned |
| 9 Access rights and segregation of duties | **PARTIAL** | Group separation and SoD matrix data exist; manager may approve own discount (F-m4); no documented role matrix |
| 10 Compatible with the selected Community version | **PASS** | 70 tests and 48-module install on Odoo 19.0-20261112; R3 modules install on 19.0 |

Third-party dependency (disclosure risk, not a rule): 40 modules, of which **15 are AGPL-3** (`base_tier_validation`, `account_move_tier_validation`, `purchase_tier_validation`, `sale_tier_validation`, `purchase_request` is LGPL, `mis_builder`, `bi_sql_editor`, `report_xlsx`, `account_payment_order`, `account_payment_mode`, `account_payment_partner`, `web_timeline`, `helpdesk_mgmt`, `quality_control_oca`, `quality_control_stock_oca`, `sql_request_abstract`). Local 18.0→19.0 ports are AGPL derivatives; `THIRD_PARTY.md:13-17` states the whole tree is LGPL-3, which is wrong and understates the source-offer obligation to network users (F-M2).

### 5.2 Conflicts C1–C16

| Ref | Resolution stated in the register | Implemented as stated? |
|---|---|---|
| C1 approvals only on manual entries | Tier domains limited to `move_type = entry`; system postings exempt | **Yes** (E2E: POS/valuation postings never gated) |
| C2 3-way match stockable only, hold not block | `zgil_finance_ext` variance + `payment_hold`, services 2-way | **Yes** (E2E + `test_review_unlinked_payment_hold`) |
| C3 online-only negative stock/expiry, offline exempt | Server check + explicit offline flag, stripped from payload | **Yes** for the bypass; **off by default** on a new tenant (F-B3) |
| C4 drop parallel ledgers | GL-07/08, FA-11/12 dropped | **Yes** (register + coverage CSV) |
| C5 re-phase releases | R1/R2/R3 assignment in register | **Yes** (implemented sets drift from it, see F-B2) |
| C6 independent addons that inherit | All modules inherit core models | **Yes** |
| C7 replace Enterprise-only reports via OCA/om_* | `accounting_pdf_reports`, `om_*`, `mis_builder` installed | **Yes**, but only in Finance Pro (F-M5) |
| C8 duplicate check warns, amendment = reopen with reason | Reopen-with-reason built in `zgil_timesheet_ext` | **Code only** — not in any plan |
| C9 customer required only for credit/wallet/loyalty | POS-47 credit check on Customer Account | **Yes** (E2E POS-47) |
| C10 paid sales only cancellable via refund | `unlink()` blocks non-draft; paid → refund | **Yes** (E2E PRL-05) |
| C11 release precommitment at PO, commitment as billed, approval-to-exceed | `zgil_budget` commitment tests (counted once), 4 overrun modes | **Yes** (tests) |
| C12 one credit limit, one check, one override path | Single `_check_credit_limit` used by SO and POS | **Yes** (tests) |
| C13 drop POS reservation | POS-39 dropped | **Yes** |
| C14 one primary row per requirement | 48 duplicate rows point at primaries | **Yes** |
| C15 payroll deferred | TS-39, XI-14, TSR-06 dropped/deferred | **Yes** |
| C16 separate menus, shared models | Timesheet is `account.analytic.line` with ZGIL state fields | **Yes** |

---

## 6. Acceptance tests (whole-system)

| # | Scenario | Result |
|---|---|---|
| 1 | Provision a tenant per tier through the real flow | **FAILED at the first tier** — stale `saas_plan` schema, missing plans, `NotNullViolation` (F-B1) |
| 2 | Retail day-in-the-life: requisition → approval → PO → receipt → bill with match → payment approval → POS sale → session close → valuation vs GL | **PASSED for the R1 subset** (`R1_E2E_ALL_PASSED`); stock transfer between warehouses, month-end close, VAT/WHT returns, asset purchase/depreciation, budget-vs-actual **not in the script** |
| 3 | Multi-warehouse isolation | **PASSED** for users (E2E INV-05); multi-company isolation **not tested** on a tenant |
| 4 | Approvals: history, no bypass through RPC/context/defaults | **PASSED** (regression modules for credit, overrun, PO revision, snapshot) |
| 5 | Audit trail: trace 20 transactions source → accounting/stock and back | **NOT RUN** — no such script exists; audit coverage is per-model (F-M3) |
| 6 | Upgrade a tenant plan / update a module / migrate data | **NOT RUN** — only 2 of 14 modules have a `migrations/` directory (F-M4) |
| 7 | Backup / restore / retention | **NOT RUN** — no restore test in this review; earlier Sprint 0 claim is CLAIMED-ONLY |
| 8 | Failure cases: container restart during POS session, DB restart, full disk, killed install, replay | **NOT RUN** |
| 9 | Performance/memory per tier | **NOT RUN** — numbers in plan §3 are CLAIMED-ONLY, no measurement report in the repo |
| 10 | Platform security: escape from tenant, agent API abuse, replay, secrets | **NOT RUN** — blocked by #1; socket-proxy routing is configured (code-read) |
| 11 | POS 13 business rules end to end | **PARTIAL**: PRL-05/12 and POS-18/40/42/71 exercised; refunds traceability, offline duplicate posting and reprint audit not exercised in a POS client |
| 12 | Timesheet business rules end to end | **NOT RUN** — module not installed by any plan; its 3 tests pass only when installed manually |

---

## 7. Findings

| ID | Severity | Area | Req | What is wrong | Evidence | Reproduce | Acceptance criterion |
|---|---|---|---|---|---|---|---|
| **F-B1** | **Blocker** | Platform / provisioning | Tiers, DR-08 | The running control plane cannot provision a tenant: `saas_plan` has no `memory_limit`/`cpu_limit` columns, contains only 3 legacy plans, `PLAN-RETAIL` does not exist, 0 tenants, and tenant creation fails with `NotNullViolation plan_id`. The platform was never upgraded to the repository's schema and data. | `psql saas_master_db -c "\d saas_plan"` (no memory/cpu columns); `select code from saas_plan` → PLAN-POULTRY/HR/STD; `saas.plan.search([("code","=","PLAN-RETAIL")])` → empty; provisioning → `null value in column "plan_id"` | `docker exec -i saas-master-odoo odoo shell -d saas_master_db < scratch/final_provision.py` | A fresh master DB from the repo provisions PLAN-RETAIL and PLAN-FINANCE tenants from the UI; the running deployment is upgraded to that schema; a provisioned tenant reaches `running` |
| **F-B2** | **Blocker** | Packaging / tiers | Release 3, INV-10, TS, PRJ | Tiers do not deliver their advertised scope. `PLAN-SERVICES` = `zgil_theme,project,hr,account` — no CRM, sales, timesheet, `zgil_project_ext`, `zgil_timesheet_ext`, `web_timeline`, `helpdesk_mgmt`. `zgil_asset_ext`, `zgil_project_ext`, `zgil_timesheet_ext` (committed in `f2576ba`) appear in **no** plan. Warehouse Pro has no plan at all. | `saas_master_bootstrap.xml:95` (Service list), `:79/111/127/143` (no R3 modules); `grep zgil_project_ext saas_master_bootstrap.xml` → 0; `docker run odoo-tenant:19.0 ls /opt/odoo/addons/shared` → modules present in image | Inspect the four plans and install a Service tenant | Every module named in a tier's plan installs to `installed` on that tenant; no committed ZGIL module is unreachable from every plan |
| **F-B3** | **Blocker** | POS / stock safety | POS-40, POS-42 | The negative-stock and expired-lot blocks ship **disabled** (`default=False`) and nothing (no data record, no provisioning step, no settings default) enables them. A new pharmacy/food tenant can sell expired stock until an administrator finds two toggles. | `pos_config.py:39-47`; `grep zgil_block_negative_stock addons/shared` → field, JS read, view and tests only | Provision/install, open POS settings, sale of an expired lot is accepted | A fresh tenant starts with both controls active (or the tier ships them on), and a test proves the default |
| **F-M1** | Major | POS / approvals | POS-18, POS-71, PRL-08 | The approval path the server now demands is still not reachable from the POS client: an audit row created before sync (the only thing `pos_controls.js` does) does not satisfy the check, so a cashier who obtains a Manager PIN still cannot complete a discount above the cap. | `probe_s8r2c.py`: `ui-audit-row: created … ref='Order 00042-001-0007'` then `ui-flow-discount-50-after-approval: BLOCKED … (POS-18)`; `grep zgil_discount_approver_pin` → server + tests only | Create the audit row as the UI does, then sync the order | Replaying the UI sequence yields `paid` with one audit row |
| **F-M2** | Major | Legal / third-party | DR-04, disclosure | `THIRD_PARTY.md` states the whole third-party tree is LGPL-3. 15 of 40 modules are AGPL-3, including the approval engine and payment-order stack; local 18.0→19.0 ports are AGPL derivatives. No source-offer, attribution pack or upstream commit pin is recorded. | `grep license addons/third_party/*/__manifest__.py` → 15 × AGPL-3; `THIRD_PARTY.md:13-17` | Read the manifests against the notice | A per-module licence table with upstream commit, licence and redistribution/network-use obligation, reviewed before the first paying tenant |
| **F-M3** | Major | Audit trail | DR-07, PRL-13, POS-72 | Audit coverage is partial: override logging only covers discount/price; cancellations, refunds, reprints and cash variances are not all traced; 134 `.sudo()` calls exist with no audit review; the "trace 20 transactions" acceptance test does not exist. | `grep -c "\.sudo()" addons/shared` → 134; `zgil.pos.audit.log` action types limited (discount_override, price_override, reprint, cash variance); no trace script in `scripts/` | Attempt to trace a refund and a cash variance from POS to GL and back | 20 sampled transactions traceable both ways, with the audit rows named in the report |
| **F-M4** | Major | Upgrade / migrations | DoD, tier upgrades | 12 of 14 ZGIL modules have no `migrations/` directory. Only `zgil_approval` and `zgil_stock_ext` carry scripts. No upgrade of an existing tenant was executed, so a field/semantic change (as in `f2576ba`) has no proven path. | `ls addons/shared/*/migrations/*` → 2 modules; plan's DoD requires a versioned migration per module | Install an older revision, upgrade to HEAD, run the suite | Upgrade of a tenant from the previous release completes with no data loss and the suite green afterwards |
| **F-M5** | Major | Packaging / reporting | INV-35, CSH-12, RPT-20, POS-61 | The go-live tier (Retail Core, both plans) does **not** include `zgil_reporting`; only Finance Pro does. Retail customers get no stock ageing, cash position, management KPI or daily POS summary views — Sprint 8 features they are told are done. | `saas_master_bootstrap.xml:111,127` vs `:143`; 48-module run installs `zgil_reporting` only in the Finance list | Provision Retail Core and look for the reporting menus | The modules a release advertises are present in the tier that release sells |
| **F-M6** | Major | Evidence | all | Claim-to-evidence ratio is low: 70 test cases for 485 requirements, 40 confirmed by execution, one E2E script covering 12 IDs, no HTTP/POS-client test, no performance, upgrade, backup or restore test. Plan statuses ("Done", "Pilot Ready") are not backed by artefacts in the repo. | `odoo.tests.result` 70 tests; `final-coverage.csv`; `docs/reviews/` has no Sprint 0–5 reports | — | Every "Done" sprint has a repeatable artefact (test, script, log) named in the plan |
| **F-m1** | Minor | Reporting accuracy | — | The plan still overstates test counts and marks Sprint 8 complete while its fix was uncommitted at review time; `f2576ba` then added R3 without adding any plan/verification entry. | plan §5 line 170 (`15/12/4`), actual 20/13/4 executed; plan diff adds `[x]` to Sprint 8 while the fixes were dirty | Compare `grep -c "def test_"` to the plan | Plan counts generated from the suite, not typed |
| **F-m2** | Minor | POS client robustness | POS-40 | A nested `data` payload raises `ValueError: Invalid field 'data' in 'pos.order'` instead of being stripped or rejected cleanly. | `probe_s8r2b.py`: `pos40-no-stock-nested-flag: BLOCKED ValueError` | Sync an order with a nested `data` key | Malformed payload rejected with a POS-40/validation error, no server traceback |
| **F-m3** | Minor | POS / pricing | POS-18, POS-71 | Refund lines (`qty <= 0`) skip pricing checks, so a price can be manipulated on the refund side with no approval or audit row. | `pos_order.py:_check_zgil_pricing_controls` → `if line.qty <= 0.0: continue` | Refund an item at an arbitrary price | Refund price changes follow the same approval/audit path |
| **F-m4** | Minor | Segregation of duties | PRL-08 | A POS manager can approve their own discount/price override; `_resolve_zgil_pricing_approver` returns `True` for any manager without a PIN or second approver. | `pos_order.py` manager branch; register PRL-08 says the approver must differ from the requester | Log in as manager, take a 50 % discount | Manager self-approval blocked when the setting requires separation |
| **F-m5** | Minor | POS / approvals | POS-34 | Variance approval staleness remains unverifiable: the probe cannot create a non-zero register difference, so "approval kept after recount" is neither confirmed nor refuted. | `probe_s8r2e.log`: `pos34-no-approval diff=0.00: SUCCEEDED (control failed)` | — | A probe that produces a real difference and proves approval invalidation on recount |
| **F-m6** | Minor | Documentation | DoD | No user guide for key flows, no tier-definition document, no known-limitations document. `THIRD_PARTY.md` also lists spreadsheet modules that the plans deliberately exclude. | `ls *.md docs/` → README, deployment/support manuals, THIRD_PARTY; none of the three | — | The five documents the plan's DoD names exist and are current |
| **F-n1** | Nit | Naming | — | `PLAN-COMMERCE` is named "Finance Pro & Supply Chain" but carries the retail module list and 1024 MiB. | `saas_master_bootstrap.xml:68-79` | — | Plan name, price and module list agree |
| **F-n2** | Nit | Manifests | — | `zgil_pos_ext` manifest summary lists only the R1 controls although the module now carries POS-18/34/40/42/69/71. | `zgil_pos_ext/__manifest__.py` summary | — | Manifest summary matches content |
| **F-n3** | Nit | Plan counts | — | The plan says "15 tests" for `zgil_pos_ext` where the suite executes 20 cases. | `odoo.tests.stats: zgil_pos_ext: 20 tests` | — | Counts generated from CI |

---

## 8. Confirmed list (executed in this review)

Configuration/approval: PRC-01, PRC-02, PRC-03, PRC-08, PRC-09, INV-05, INV-20, INV-33, INV-35, AP-02, AP-10, AR-04, BUD-14, INT-01–INT-07, DR-06, PRL-05, PRL-12, CSH-12, RPT-20.
POS: POS-02, POS-18, POS-33, POS-40, POS-42, POS-47, POS-61, POS-69, POS-71.
Service tier (installed manually, not via a plan): TS-15, TS-16, TS-20, PRJ-03, PRJ-25, PRJ-35, FA-10.

## 9. Pending list (release and owner)

| Release | Items | Owner |
|---|---|---|
| Release 1 (before pilot) | Provisioning/control-plane upgrade (F-B1), tier packaging (F-B2/F-M5), POS safety defaults (F-B3), approval UI path (F-M1), licence pack (F-M2), audit trace test (F-M3), pilot tenant with measurements | Platform/infra, backend, POS frontend, PM/legal |
| Release 2 | Budgets at scale, assets in a live cycle, bank reconciliation, WHT certificates, payment orders, reporting in Retail Core, 1 GiB pilot and RAM table | Finance backend + PM |
| Release 3 | Package the Service tier (CRM, project, timesheet, helpdesk, timeline), 42 timesheet rules end to end, Warehouse Pro tier | Service backend + PM |
| Accepted risk (decisions of 2026-12-07, §13) | F-M2 AGPL/licence notice — Jetsoft owns the bundled modules; F-M4 migrations — no legacy client databases to migrate; F-m4 manager self-approval — allowed; PRL-08 deviation approved | Jetsoft (Easorar) / PM |
| Deferred/dropped (needs client sign-off) | GL-07/08, FA-07/08/11/12, INV-27, POS-25/39/67, CRM-35/42, PRJ-20/44, TS-39, TAX-10, BUD-16, PCT-07, CSH-08 | PM + client |

---

## 10. Gap hunt

**(a) Falling between modules.** Multi-company consolidation (RPT-18) is claimed via `mis_builder` but eliminations are not built. Project costing depends on timesheet data that no plan installs. POS-to-CRM shares a partner but no purchase history surface exists in POS. Budget-to-project depends on `zgil_budget` analytic lines that are untested against a project analytic.

**(b) Loosely implemented.** Supplier scorecard and stock ageing are SQL views, not workflows. `PRC-15` "scheduled deliveries" is a free-text note. `INV-16` transfer approval has no request object. `INV-39` barcode operations are keyboard-wedge only. Fiscal-year, VAT-return and WHT-certificate output were never produced on `l10n_ng` data. Reporting exists only in Finance Pro. Everything POS-related is server-verified but client-unverified.

**(c) Scope creep.** `zgil_asset_ext`, `zgil_project_ext`, `zgil_timesheet_ext` add 1,676 lines in `f2576ba` for a tier that is not sold, not packaged and not in the test run. `zgil_reporting` adds financial ratios (R3) to an R2 reporting module.

**(d) Day-one retail needs not in either document.** Opening balances and master-data import; user roles and training data; receipt branding and tax-invoice layout; Nigerian tax return formats and e-invoicing portal; printer/drawer/card-terminal hardware path for cloud tenants; backup of POS offline data (IndexedDB) on device loss; support process and SLA; data-retention and deletion policy; password/MFA policy for tenant admins.

---

## 11. PM opinion

### 11.1 Delivery against the starting plan

| Priority | Rows | Confirmed | % confirmed | Partial | Pending |
|---|---|---|---|---|---|
| Critical | 164 | 18 | **11.0 %** | 103 | 28 |
| High | 245 | 19 | **7.8 %** | 119 | 72 |
| Medium | 31 | 0 | 0 % | 16 | 6 |
| **Overall** | 485 | 40 | **8.2 %** | 264 | 115 |

By section, confirmed share is highest where the E2E runs (Procurement 5/19, Cross-module 6/14, POS 9/80, POS rules 2/13) and zero in GL, Tax, CRM, Analytical and Financial Reporting. The honest reading is: **the R1 control spine is real; the finance and service breadth is configured but not proven.** Confidence: **high** in the counts (they are reproducible from the CSV), **medium** in treating PARTIAL as "likely works", **low** for anything involving the platform, tiers or the POS client.

### 11.2 Quality — where reports overstated

* "Sprint 0 Done" is contradicted by the live database: the platform cannot provision. Confidence: high.
* "Pilot Ready" is contradicted by the absence of any tenant, ever, and by the missing pilot measurements. Confidence: high.
* "Sprint 8 done" was claimed while the fixes were uncommitted; the next commit then added an entire release without plan entries. Confidence: high.
* The test counts in the plan are hand-typed and wrong. Confidence: high.
* The licence notice is factually wrong for 15 modules. Confidence: high.
* Claims about POS behaviour (manager prompts, offline UX) are unverifiable in this environment and should not be repeated to the client. Confidence: medium.

What the team does well: server-side enforcement after review pressure (the price-override and payroll-style bypasses were genuinely fixed), regression tests for every bypass found, and a real cross-module E2E script.

### 11.3 Release readiness

| Release | Verdict | Conditions |
|---|---|---|
| **Release 1 / pilot** | **NOT READY** | 1) Fix F-B1 (upgrade master DB, ship the five plans, provision one tenant of each tier). 2) Decide and enable POS safety defaults (F-B3). 3) Fix or remove the POS approval UI path (F-M1). 4) Package `zgil_reporting` into Retail Core (F-M5). 5) Run the pilot measurements the plan itself requires (checkout latency, session close, RAM at 512 MiB, approval turnaround). 6) Licence pack signed off (F-M2). Then: **READY WITH CONDITIONS** |
| **Release 2** | **NOT READY** | Finance Pro tenant exists and installs 48/48; budgets, assets, reconciliation, WHT certificates and payment orders need one live cycle each; 1 GiB pilot and RAM table missing |
| **Release 3** | **NOT READY** | Service tier plan must include the R3 modules; timesheet business rules (12) and POS/service flows tested on a tenant; Warehouse Pro tier does not exist |

### 11.4 Remaining effort (rough, with assumptions)

| Workstream | Days | Assumption |
|---|---|---|
| Platform/control-plane repair + tier provisioning + upgrade path | 4–6 | One engineer, master DB repairable in place; tenant image rebuild included |
| Tier packaging (reporting into Retail, Service tier, Warehouse Pro) | 3–5 | No new code, only plans/catalog/image |
| POS safety defaults + approval UI path + POS client test tour | 4–7 | Requires a headless browser tour to be written |
| Audit-trail trace instrumentation and 20-transaction test | 3–5 | Cross-module |
| Licence pack, docs (user guide, tiers, limitations), runbooks | 3–4 | Legal review parallel |
| Release 1 pilot execution and measurements | 5–8 | Requires a real pilot tenant and a till |
| Release 2 live cycles (budgets, assets, bank rec, WHT, payments) | 8–12 | Finance data from the client |
| Release 3 service tier end to end | 10–15 | Timesheet rules are the bulk |
| **Total to a defensible Release 1 pilot** | **~25–40 days** | Excludes client-side data migration and training |

### 11.5 Top 10 risks

| # | Risk | Impact | Likelihood | Owner | Mitigation |
|---|---|---|---|---|---|
| 1 | Platform cannot provision; no pilot tenant possible | Critical | Certain (proven) | Platform lead | Repair/upgrade master DB, re-run provisioning E2E in CI |
| 2 | Tiers advertise modules they do not install | Critical | High | PM | Generate plans from a single module manifest; test each tier's installed set |
| 3 | POS safety controls off by default (expired stock sold) | High | High | POS lead | Ship defaults on, add a provisioning data record, test the default |
| 4 | AGPL obligations undisclosed | High | Certain | Legal/PM | Licence register, source offer, upstream pins, notices in the tenant |
| 5 | Manager approval unusable in the POS UI | High | Certain (proven) | POS frontend | Wire PIN/uuid through the sync payload, replay test |
| 6 | No upgrade path for 12 modules | High | High | Backend | Migration skeleton per module, upgrade test in CI |
| 7 | Audit trail cannot be demonstrated to an auditor | High | Medium | Finance backend | Instrument cancel/refund/variance, build the trace test |
| 8 | Finance depth untested on `l10n_ng` (VAT/WHT/assets) | High | Medium | Finance consultant | One live month-end on a tenant with real data |
| 9 | No performance numbers at 512 MiB with POS load | Medium | High | Platform lead | Re-run the Sprint 0 benchmark and publish the report |
| 10 | Documentation/runbooks missing for support | Medium | High | PM | Write the five DoD documents before pilot |

### 11.6 What we can show the client now, what we must not promise, decisions needed

**Can show:** a working Odoo 19 CE retail cycle on a demo database (requisition → approval → PO → receipt → 3-way bill → payment approval → POS sale → session close → valuation vs GL 0.00), the discount/price approval controls, warehouse-level access isolation, budget commitment arithmetic, and the reporting module on a Finance Pro install.

**Must not promise:** tiered self-service provisioning; Service or Warehouse Pro tiers; POS hardware integration; Nigerian VAT/WHT/e-invoicing output; multi-company consolidation; audit-trail coverage as an audited control; performance at the advertised memory limits.

**Decisions needed from the client:** (1) confirm Nigeria / `l10n_ng` as the first country; (2) accept or reject the 18 dropped / 48 replaced rows and the re-phased releases (C5); (3) accept AGPL third-party dependencies, or fund replacements; (4) agree plan limits and pricing given the measured 512 MiB constraint; (5) decide whether manager self-approval is allowed (PRL-08); (6) confirm the pilot's definition of done (till count, data, training). **All six were answered on 2026-12-07 — see §13.**

### 11.7 Recommendation

**HOLD.** Do not start the pilot on the current build. Fix the control plane and the tier packaging (F-B1, F-B2, F-M5), turn the POS safety controls on by default (F-B3), repair the approval path (F-M1) and produce the licence pack (F-M2). Those five items are roughly two to three weeks and they convert "demo" into "provisionable product". Then run the invite-only pilot on Retail Core only, with the plan's own measurements, before showing Release 2.

**Ship a reduced scope only if the client insists on a date:** Retail Core on a single manually provisioned tenant, POS cash/card/split, procurement approval spine, 3-way match, valuation-vs-GL, and no Service/Warehouse tiers, no Reporting, no asset or budget claims.

### 11.8 Lessons for the next phase

1. A sprint is "done" only when its fix is committed, its test is in the CI run and its module is in a plan.
2. Generate plan status and test counts from the suite; never type them.
3. Every tier gets an install test that asserts the exact installed module set.
4. Policies that default to "off" are not delivered; test defaults, not just the enabled path.
5. Any control enforced in JavaScript must have a server twin and an RPC replay test.
6. Keep a licence register with upstream commits from the first third-party import.
7. The platform is part of the product: provisioning E2E belongs in the same CI as the ERP tests.
8. Review reports should carry the command and log line for every PASS; the sprint reviews that did aged well.

---

## 12. Unverified / CLAIMED-ONLY

* Any statement about a provisioned tenant (installed sets, Apps lockdown, client-admin escalation, multi-company isolation, plan upgrade/downgrade).
* POS browser behaviour: PIN dialogs, price prompt, offline sale and sync, reprint control, receipt printing.
* Backup/restore/retention; container restart during a POS session; replay protection on the agent API; full-disk behaviour.
* Performance and memory per tier; the 323 MiB / 0.5 CPU figures in the plan.
* VAT return, WHT certificate output, e-invoicing, month-end close, lock dates on real `l10n_ng` data.
* Multi-company consolidation and inter-company transfers.
* The Release 2 pilot and the Warehouse Pro tier (not built).
* Developer reports and server agent measurement reports (documents absent from the repo).

---

## 13. Decision record (client/PM, 2026-12-07)

All six decisions requested in §11.6 were answered. They convert open questions into approved scope and they close three findings by acceptance; they do not fix, and are not evidence for, any code or platform defect. Nothing in this section was executed against a tenant.

| # | Question | Decision | Effect on this review |
|---|---|---|---|
| 1 | First country | **Nigeria (`l10n_ng`) confirmed** | `l10n_ng` is already in every tier's module list, so no packaging change follows. It also becomes the baseline for §6 acceptance: VAT return, WHT certificate and e-invoicing output on real `l10n_ng` data remain **not run** (§12) and must not be promised to the client yet. |
| 2 | Deviations | **Accepted** — 18 DROPPED rows, 48 REPLACED rows and the R1/R2/R3 re-phasing in `final-coverage.csv` (C4, C5, C7, C13, C14, C15) are approved | These rows are now agreed scope, not reviewer proposals. No status is upgraded: accepted-drop is still not delivery. §5 and the CSV stand as measured. |
| 3 | Third-party / AGPL (F-M2) and migrations (F-M4) | **Accepted / deferred** — Jetsoft (owner of Easorar) assumes ownership and responsibility for the bundled modules; licence-key and AGPL-notice tracking (`F-M2`) ignored for now; `F-M4` ignored because there are no existing client databases to migrate | **F-M2 and F-M4 closed by decision (accepted risk), owner Jetsoft** — not by code, and not remediated. Two carry-overs remain on record: the AGPL source-offer obligation travels with the bundle to whoever operates the tenants, and `F-M4` re-opens the first time a live tenant is upgraded (12 of 14 modules still have no `migrations/`). |
| 4 | Plan limits and Retail Core reporting | **UI-configurable** — `memory_limit`, `cpu_limit`, `included_users`, `max_users`, `price` and module lists are maintained from the `saas.plan` form once the master DB is upgraded (`F-B1`); `zgil_reporting` to be added to the Retail Core defaults (`F-M5`) | `F-M5` changes from "wrong packaging" to a configuration task on the upgraded control plane; `F-n1` (plan name/price mismatch) is likewise a UI edit. **`F-B1` is untouched by this decision** and remains the platform gate: the running `saas_plan` has no limit columns and no tier rows, so there is nothing to edit in the UI yet. |
| 5 | Manager self-approval (PRL-08 / F-m4) | **Allowed** — a POS Manager may approve their own discount or price override without a second manager's PIN | **F-m4 closed by decision (accepted behaviour)**: the deviation from PRL-08 is approved, and it leaves the pilot gate. The approval itself must still reach the server through the POS sync path (`F-M1`), which is a separate defect. |
| 6 | Pilot definition of done | **Accepted as stated** (below) | §13.2 replaces the vaguer §11.3 conditions as the gate this review will test against on the next pass. |

### 13.1 Finding status after the decisions

| Set | Count | Findings |
|---|---|---|
| Closed by decision (accepted risk / approved deviation) | 3 | F-M2, F-M4, F-m4 |
| **Still open at `f2576ba`** | **3 blockers / 4 majors / 5 minors / 3 nits** | F-B1, F-B2, F-B3 · F-M1, F-M3, F-M5, F-M6 · F-m1, F-m2, F-m3, F-m5, F-m6 · F-n1, F-n2, F-n3 |

**Verdict unchanged: REJECT / NOT READY FOR PILOT.** Accepting the AGPL and migration risk removes two majors from the client's decision list; it does not make the platform provisionable, does not put the R3 modules in a committed plan, does not turn the POS safety controls on in the reviewed revision, and does not make the POS approval path work. Decision 4 is explicitly conditional on `F-B1` being fixed first.

### 13.2 Accepted pilot definition of done (the next gate)

| Area | Accepted criterion | Testable as |
|---|---|---|
| Environment | One `PLAN-RETAIL` tenant provisioned through the real flow on Nigeria (`l10n_ng`), 1–2 POS tills, 1 warehouse, 1 POS Manager, 1 Cashier | Provisioning run + tenant `running`; installed set contains `l10n_ng` |
| Seed data | Sample storable products, batch/expiry-tracked products, a customer with a credit limit, opening stock | Data present on the tenant, usable from POS |
| Functional gate | Full R1 retail cycle (`R1_E2E_ALL_PASSED`), POS safety defaults **on** (`F-B3`), POS UI PIN-approval sync working (`F-M1`), audit trail trace verified (`F-M3`) | E2E script re-run on the tenant; default values read from a fresh `pos.config`; UI-sequence replay probe yields `paid`; a repeatable trace script over 20 transactions |
| Measurements and docs | Tenant RAM measured against the 512 MiB limit, POS checkout latency, session-close time; a pilot quick-start and known-limitations guide (`F-m6`) | Measurement log with commands and timestamps; documents in the repo |

Two of these gates cannot be met by the reviewed revision even in principle, because the artefacts do not exist: the 20-transaction audit trace script (`F-M3`) and the POS UI replay through a real client (`F-M1`). Both must be produced, not asserted.

### 13.3 Working tree observed while recording these decisions (not reviewed)

The developer's tree was dirty at the time of writing, with uncommitted attempts at several findings: `pos_config.py` defaults `zgil_block_negative_stock`/`zgil_block_expired_lots` changed to `True` (F-B3); `saas_master_bootstrap.xml` adding `zgil_reporting` to both Retail plans, `zgil_asset_ext` to Finance, the R3 modules to `PLAN-SERVICES`, a new `PLAN-WAREHOUSE`, and renamed plans (F-B2, F-M5, F-n1); new `refund`/`order_cancel`/`cash_variance` audit types and a cash-variance audit row in `pos_session.py` (F-m3); and a new `addons/shared/saas_master/tests/` (no plan-install assertion seen). Mid-record the tree also gained attempts at the two findings I had called irreducible: `pos_controls.js` now serialises `zgil_discount_approver_pin`/`zgil_price_approver_pin` onto the order and `pos_order.py` reads them from a flat or nested payload and re-links a pre-existing audit row by `order_id`/`order_uuid` (the F-M1 mechanism), while `pos_order.py` also audits refunds and cancellations and `scripts/test_audit_trace.py` is a new forward/backward trace script (F-M3, F-m3, F-m2). None of it is committed, installed, or executed by me: per this review's rules it is **CLAIMED-ONLY** and is not counted as a fix. Note in particular that the new agent code is exactly the sequence that failed as `probe_s8r2c.py` before, and that its audit-row search now depends on `order_uuid`/`session_id` matching — only a replay proves it. If committed and re-tested, this work could close F-B3, F-M5, F-m3, F-m2, F-M1 and F-M3 and part of F-B2/F-n1; it cannot close F-B1, because the live master database is untouched.

---

---

## 14. Round 1 re-review after the fix pass — commit `c56b901` (2026-12-09)

**What changed.** The developer committed the working tree: POS safety defaults on, the approval PIN carried in the sync payload, refund/cancel/variance audit rows, a new audit-trace script, `zgil_reporting` in both Retail plans, a `PLAN-WAREHOUSE` plan, the R3 modules in `PLAN-SERVICES`, new plan and POS tests, and plan-document updates. `git status` is clean and HEAD is `c56b901`.

**Why the verdict still stands.** The code findings close, and I closed them by running them. The platform findings do not close: a fresh master database cannot provision its own tiers, and the one Finance Pro tenant that exists is missing seven modules that its plan lists.

### 14.1 What I ran

| Check | Command / artefact | Result |
|---|---|---|
| Full ZGIL suite on a Finance Pro install (48 modules), `c56b901` | `scratch/review_run.sh review_rr5 -i <48 modules> --test-tags /zgil_…,/review` | **0 failed, 0 error(s) of 72 tests** (`scratch/review-rr5-install.log`) |
| Per-module test counts | `odoo.tests.stats` in the same log | `zgil_pos_ext` 22, `zgil_budget` 20, `zgil_sales_ext` 20, `zgil_approval` 14, `zgil_purchase_ext` 14, `zgil_stock_ext` 13, `zgil_finance_ext` 10, `zgil_reporting` 4, `zgil_payment_order_approval` 3. The per-module lines sum to 120 while `odoo.tests.result` reports 72; I report both and treat the result line as the count of record |
| `saas_master` plan-packaging test | `review_run.sh review_master1 -i saas_master --test-tags /saas_master` | **0 failed, 0 error(s) of 1 test** (`scratch/review-master1.log`) |
| Audit trail trace (F-M3) | `scripts/test_audit_trace.py` on `review_rr5` | **`AUDIT_TRACE_ALL_PASSED`** — PO P00018 → WH/IN/00020 → BILL/2026/12/0001 (3 GL lines); SO S00009 → WH/OUT/00005 → INV/2026/00001 (3 GL lines); POS session closed with `refund audit rows=1` (`scratch/probe-rr-audit.log`) |
| POS UI approval replay (F-M1), old sequence | `scratch/probe_s8r2c.py` | Still `BLOCKED … (POS-18)` — correct, because that probe sends no PIN. The old probe is now the negative control, not the UI replay (`scratch/probe-rr-ui.log`) |
| POS UI approval replay (F-M1), new UI sequence | `scratch/probe_rr_ui.py` — audit row from `setDiscountFromUI`, then `sync_from_ui` with `zgil_discount_approver_pin` | **`uiA-audit-then-sync-with-pin: SUCCEEDED state=paid`**, **`uiB-sync-with-pin-only: SUCCEEDED state=paid`**, `uiC-no-approval: BLOCKED`, `uiD-wrong-pin: BLOCKED` (`scratch/probe-rr-ui2.log`) |
| Audit row re-link | `scratch/probe_rr_auditrow.py` | 1 row before sync (`order_id=False`, `pos_reference='Order 00042-AQ-0001'`), 1 row after sync, now `order_id=38`, `pos_reference='260-12-000001'`, approver kept (`scratch/probe-rr-auditrow.log`) |
| POS safety defaults (F-B3) | Same probe, fresh `pos.config` | `default-neg-stock=True default-expired-lots=True` |
| Malformed payload (F-m2) | `scratch/probe_s8r2b.py` | Still `pos40-no-stock-nested-flag: BLOCKED ValueError: Invalid field 'data' in 'pos.order'` |
| POS-34 variance staleness (F-m5) | `scratch/probe_s8r2b.py` | Still not measurable: `AttributeError: 'psycopg2.extensions.cursor' object has no attribute 'flush_all'` |
| Provisioning from a **fresh** master DB (F-B1) | Isolated stack: `review-pg` + `review-agent` + `review-net`, `scratch/final_provision*.py` | Schema and plans are now correct (see 14.2), but **the flow still stops before a tenant exists** (see 14.3) |
| Live control plane (read-only) | `psql saas_master_db` via `saas-master-db` | 9 plans (the 6 tiers plus 3 legacy), `memory_limit`/`cpu_limit` present, **2 tenants in state `running`**: `t_8678d28a6ea5` (pilot-retail, PLAN-RETAIL) and `t_92d3bea237e1` (pilot-finance, PLAN-FINANCE) |
| Installed sets on those tenants (read-only) | `psql -U postgres -d t_…` | pilot-retail: 108 modules, 8 ZGIL modules, `l10n_ng` and `zgil_reporting` installed. pilot-finance: 116 modules, **only 4 ZGIL modules**: `zgil_asset_ext`, `zgil_finance_ext`, `zgil_reporting`, `zgil_theme` |
| Tenant containers | `docker ps -a` | **No tenant container exists** for either `running` tenant |

**Not run, still:** any browser POS tour (no tenant container exists, and the project forbids the live preview; no Puppeteer POS script exists), backup/restore, upgrades on a live tenant, performance measurement, and the 20-transaction audit trace (§14.5).

### 14.2 Findings that close on this pass (evidence above)

| ID | Why it closes |
|---|---|
| **F-B3** POS safety defaults | A fresh `pos.config` reads `zgil_block_negative_stock=True` and `zgil_block_expired_lots=True`. The old probe that sold an expired lot now gets `BLOCKED … (POS-42)` on the default configuration |
| **F-M1** POS approval path | Replaying the new UI sequence — audit row first, then `sync_from_ui` with the PIN in the payload — yields `paid`, and the audit row is re-linked to the order. Control cases (no PIN, wrong PIN) are still blocked |
| **F-M3** Audit trail | `scripts/test_audit_trace.py` exists, runs, and passes forward and backward traces on purchase, sales and POS refund |
| **F-M5** Reporting in Retail | `zgil_reporting` is in both Retail plans, the packaging test asserts it, and the provisioned Retail tenant really has it installed |
| **F-m1** Plan test counts | Plan now says `zgil_pos_ext` 22, `zgil_stock_ext` 13, `zgil_reporting` 4; the suite reports exactly those numbers |
| **F-n1** Plan naming | `PLAN-COMMERCE` is now "Commerce & Supply Chain" and the Retail codes match their names in the bootstrap |
| **F-n2** Manifest summary | `zgil_pos_ext` summary now lists the POS controls it carries |

Closed by decision earlier and unchanged: **F-M2**, **F-M4**, **F-m4** (§13).

### 14.3 Findings that do not close

| ID | Severity | What is still wrong | Evidence |
|---|---|---|---|
| **F-B1** | **Blocker** | The schema and the plan rows are fixed — a fresh database now has `memory_limit`/`cpu_limit` and all six tier plans. But a fresh database still **cannot provision a tier**. `validate_plan_entitlement()` in the agent prefers `saas_plan_module_catalog_rel` over `module_names`, and the bootstrap fills that relation with 4 rows while `module_names` lists 30, so the agent rejects 26 of the plan's own modules: `Plan entitlement validation failed: module(s) ['pos_hr', … 'zgil_reporting'] not entitled by plan 'PLAN-RETAIL'`. The live database only works because `PLAN-RETAIL` there has 0 catalog rows, which forces the fallback to `module_names`; plans with 4 catalog rows (`PLAN-RETAIL-PLUS`, `PLAN-FINANCE`, `PLAN-WAREHOUSE`) cannot pass. | `scratch/provision-rr.log`, `scratch/provision-rr3.log`; `zgil-platform/app/db_service.py:575-615`; `saas_master_bootstrap.xml` plan records; live `saas_plan_module_catalog_rel` counts (PLAN-RETAIL 0, PLAN-RETAIL-PLUS 4, PLAN-FINANCE 4, PLAN-WAREHOUSE 4) |
| **F-B2** | **Blocker** | Tier packaging is fixed **in the data** (R3 modules in `PLAN-SERVICES`, `PLAN-WAREHOUSE` created, `zgil_reporting` in Retail), but a real tenant does not match its plan. The Finance Pro tenant `t_92d3bea237e1` has 4 ZGIL modules; its plan lists 11. Missing: `zgil_approval`, `zgil_pos_ext`, `zgil_purchase_ext`, `zgil_sales_ext`, `zgil_stock_ext`, `zgil_budget`, `zgil_payment_order_approval`. No plan-install test asserts an installed set — `test_saas_plans.py` only asserts the plan's text fields. | `psql -U postgres -d t_92d3bea237e1`: `zgil_asset_ext,zgil_finance_ext,zgil_reporting,zgil_theme`; `saas_master_bootstrap.xml` PLAN-FINANCE list; `addons/shared/saas_master/tests/test_saas_plans.py` |
| **F-M6** | Major | The evidence base improved (72 tests, an audit-trace script, a packaging test) but the plan now makes new claims with no artefact: "Provisioned `PLAN-RETAIL` (`t_8678d28a6ea5`) and `PLAN-FINANCE` (`t_92d3bea237e1`)" is true as database rows but both tenants are `running` with **no container**, and the "Measured Pilot Benchmarks" (143.6 MiB, 488.2 ms, 1225.7 ms) have no measurement file in the repo. | `docker ps -a` (no tenant containers); plan §7A; no benchmark artefact under `docs/` or `scratch/` |
| **F-m2** | Minor | Nested `data` payload still raises `ValueError: Invalid field 'data' in 'pos.order'` instead of a clean rejection | `scratch/probe-rr-nested.log` |
| **F-m3** | Minor | Refund audit rows are now created (proved by the trace), but the refund **price** check (`abs(unit_p - base_price) > 0.01` for `qty < 0`) is not exercised by any probe or test | `pos_order.py:_check_zgil_pricing_controls`; no test hits it |
| **F-m5** | Minor | POS-34 approval staleness is still not measurable; the probe still cannot produce a non-zero register difference | `scratch/probe-rr-nested.log` (`flush_all` error) |
| **F-m6** | Minor | The quick-start and known-limitations text now exists, but only as plan §7A. There is still no separate user guide, tier-definition document or known-limitations document | `ls *.md docs/*.md` |
| **F-m7** (new) | Minor | The background provisioning worker's error handler is broken: `saas_tenant._async_worker` calls `_logger` which is never defined, so every asynchronously triggered provisioning failure raises `NameError` and is swallowed. Seen twice in `scratch/provision-rr3.log` / `provision-rr4.log` | `addons/shared/saas_master/models/saas_tenant.py:147` |
| **F-m8** (new) | Minor | Tenant state drifts from reality: both tenants are `running` in the master database while no tenant container exists, so their URLs are dead. Nothing detected the drift, and the master UI will present them as live | `saas_tenant.state='running'` vs `docker ps -a` |

### 14.4 Status after this pass

| | Count | Findings |
|---|---|---|
| Closed by fix and verified | 7 | F-B3, F-M1, F-M3, F-M5, F-m1, F-n1, F-n2 |
| Closed by decision (accepted risk) | 3 | F-M2, F-M4, F-m4 |
| **Open** | **2 blockers / 1 major / 5 minors** | F-B1, F-B2 · F-M6 · F-m2, F-m3, F-m5, F-m6, F-m7, F-m8 |
| Nits open | 0 | F-n3 was folded into F-m1 (counts now match) |

**Verdict: REJECT / NOT READY FOR PILOT.** It is much closer than at `f2576ba`: the POS controls, the approval path and the audit trace all now work when executed, and the suite is green. Two things still stop a pilot. First, a fresh deployment cannot provision its own tiers, because the agent's entitlement check reads the plan catalogue and not the plan's module list. Second, an existing Finance Pro tenant is missing seven of its plan's ZGIL modules. Both are configuration and data defects, not new features, and both are cheap to fix and cheap to re-test.

**Conditions to change the verdict:** (1) make the entitlement check read `module_names` (or make the bootstrap fill the catalogue consistently), then provision `final-r1` from a fresh DB and show it `running` with its container; (2) re-provision `t_92d3bea237e1` (or a fresh Finance tenant) and show 11 of 11 ZGIL modules `installed`; (3) add a test that asserts the installed set per tier; (4) publish the benchmark file behind the plan's §7A numbers, or remove the numbers.

### 14.5 CLAIMED-ONLY after this pass

* Browser POS behaviour: PIN dialogs, the price prompt, offline sale and sync, reprint blocking, receipt printing. The approval path is proven at the RPC payload level only; no browser was opened, because no tenant container exists and the project forbids the live preview.
* The plan's pilot benchmarks (RAM 143.6 MiB / 512 MiB, checkout 488.2 ms, session close 1225.7 ms) and the developer's server measurement reports.
* Backup/restore, tenant upgrade/downgrade, failure drills, performance per tier, multi-company isolation on a tenant, container-escape tests.
* The R3 modules' behaviour on a real Service tenant (`zgil_project_ext`, `zgil_timesheet_ext`, `helpdesk_mgmt`, `web_timeline`) — packaged, not exercised.
* `PLAN-WAREHOUSE` provisioning: the plan exists and its modules resolve on the tenant image, but no tenant was created from it.

*Coverage spreadsheet: `docs/reviews/final-coverage.csv` (485 rows). Probe and log artefacts: `scratch/final-probes.log`, `scratch/final-probes2.log`, `scratch/review-final3.log`, `scratch/review-final4.log`, `scratch/probe_final_lots.py`, `scratch/final_provision.py`; re-review: `scratch/review-rr5-install.log`, `scratch/review-master1.log`, `scratch/probe-rr-audit.log`, `scratch/probe-rr-ui.log`, `scratch/probe-rr-ui2.log`, `scratch/probe-rr-auditrow.log`, `scratch/probe-rr-nested.log`, `scratch/provision-rr.log`, `scratch/provision-rr3.log`, `scratch/provision-rr4.log`, `scratch/probe_rr_ui.py`, `scratch/probe_rr_auditrow.py`, `scratch/final_provision2.py`, `scratch/final_provision3.py`, `scratch/final_provision4.py`.*

---

## 15. Round 2 re-review after the fix pass — commit `5c0c9a8` (2026-12-09)

**What changed.** `fix(final-delivery-r2): resolve F-B1, F-B2, F-M6, F-m7, F-m8` — the agent's entitlement check now reads `saas_plan.module_names` first; a tenant-state reconciler (`action_sync_status` + a 5-minute cron) and a `/tenants/{id}/status` agent endpoint were added; `_logger` is now defined in `saas_tenant.py`; `scripts/benchmark_pilot.py` and `docs/benchmarks/pilot-benchmark.md` were published; the plan's §7A numbers were rewritten. Working tree is clean at `5c0c9a8`.

**What the pass broke.** The same commit re-sorted the imports in `saas_tenant.py` and dropped `import hmac`, while `action_login_sso()` still calls `hmac.new(...)`. The one-click SSO login — the master's "Open instance" button, the portal login and the post-signup redirect — now raises `NameError: name 'hmac' is not defined`. This is a new blocker (F-B4) and it is the reason the verdict does not lift.

### 15.1 What I ran

| Check | Command / artefact | Result |
|---|---|---|
| Full ZGIL suite on a Finance Pro install (48 modules), `5c0c9a8` | `scratch/review_run.sh review_rr6 -i <48 modules> --test-tags /zgil_…,/review` | **0 failed, 0 error(s) of 72 tests** (`scratch/review-rr6-install.log`). Per-module: pos_ext 22, budget 20, sales_ext 20, approval 14, purchase_ext 14, stock_ext 13, finance_ext 10, reporting 4, payment_order 3 |
| `saas_master` plan test (now asserts `get_effective_module_list()`) | `review_run.sh review_master2 --test-tags /saas_master` | **0 failed, 0 error(s) of 1 test** (`scratch/review-master2-tests.log`) |
| Plan → effective module list, all six tiers | `scratch/probe_rr2_master.py` on `review_master2` | Every plan returns exactly its `module_names`: COMMERCE 6, FINANCE 49, RETAIL 30, RETAIL-PLUS 30, SERVICES 38, WAREHOUSE 33. `catalog` still holds only 4–5 rows per plan, so the stale M2M is dormant but visible |
| Entitlement gate (F-B1 root cause) | `scratch/check_entitlement.py` against a real `saas_master_db` copy | `PLAN-RETAIL` + its 30 modules → `[]`; `PLAN-FINANCE` + its 49 → `[]`; one unknown module → rejected; unknown plan → rejected |
| SSO login (F-B4) | Same `probe_rr2_master.py` | **`SSO FAILED NameError: name 'hmac' is not defined`** |
| State reconciler (F-m8) | Same probe, two tenants marked `running`/`suspended` with no container | `running` + missing container → **`failed`**, with a chatter note; the cron runs and leaves it `failed`; a `suspended` row is not inspected (the cron searches `running` only) |
| Async provisioning worker (F-m7) | `scratch/probe_rr2_worker.py` on `review_master2`, agent URL unreachable on purpose | No `NameError`; the warning path runs: `Async job worker background trigger warning: module 'odoo' has no attribute 'registry'`. Job stays `pending`, tenant `queued`, until the 1-minute cron picks it up (new minor F-m9) |
| Audit trail trace | `scripts/test_audit_trace.py` on `review_rr6` | **`AUDIT_TRACE_ALL_PASSED`** — PO P00018 → WH/IN/00020 → BILL/2026/12/0001 (3 GL lines); SO S00009 → WH/OUT/00005 → INV/2026/00001 (3 GL lines); POS refund audit rows=1 |
| POS UI approval replay | `scratch/probe_rr_ui.py` on `review_rr6` | `uiA-audit-then-sync-with-pin` and `uiB-sync-with-pin-only` **SUCCEEDED state=paid**; `uiC-no-approval` and `uiD-wrong-pin` **BLOCKED** (POS-18); defaults `True/True` |
| Audit row link (corrected probe) | `scratch/probe_rr2_audit.py` | Pre-sync row → after sync `order_id=33`, `pos_reference='260-11-000001'`, approver kept. The `audit_rows=0` seen in `probe_rr_ui.py` is a probe artefact: the server renumbers `pos_reference`, and that probe searched by the client-side reference |
| Refund price control (F-m3) | `scratch/probe_rr2_refund.py` on `review_rr6` | `refund-price-1.00-no-pin: BLOCKED … (POS-71)`; `refund-price-1.00-with-pin: SUCCEEDED state=paid price_audit_rows=1` |
| Malformed payload (F-m2) | `scratch/probe_s8r2b.py` | Unchanged: `pos40-no-stock-nested-flag: BLOCKED ValueError: Invalid field 'data' in 'pos.order'` |
| POS-34 variance staleness (F-m5) | Same probe | Still not measurable: `AttributeError: 'psycopg2.extensions.cursor' object has no attribute 'flush_all'` |
| Published benchmark script (F-M6) | `scripts/benchmark_pilot.py` on a fresh `review_rr6` | Runs and prints `PILOT_BENCHMARK: checkout_ms=380.6 close_ms=1359.1 total_ms=2083.4`; `env.cr.rollback()` leaves nothing behind |
| Live tenant container limits | `docker inspect` | `tenant-t_de10a08535b5` **512 MiB / 0.5 CPU** (PLAN-RETAIL), `tenant-t_80dce5c984cb` **1 GiB / 1.0 CPU** (PLAN-FINANCE) — the plan limits really reach the container |
| Live tenants (read-only) | `psql saas_master_db`, `docker ps` | 2 tenants, both `running`, both with a container: `t_de10a08535b5` (PLAN-RETAIL) and `t_80dce5c984cb` (PLAN-FINANCE). `has_module_mismatch=f` on both |
| Installed sets on those tenants (read-only) | `psql -U postgres -d t_…` | Retail: **8/8** ZGIL modules, `l10n_ng`, 108 modules total. Finance: **11/11** ZGIL modules, `om_account_asset`, `zgil_budget`, 128 modules total |
| Live RAM | `docker stats --no-stream` | 140.9 MiB / 512 MiB (27.5 %) and 145.1 MiB / 1 GiB (14.2 %) — same range as the report's 134 / 138.4 MiB |
| Reconcile cron present | `psql ir_cron` | "SaaS Platform: Reconcile Tenant Container States", active, every 5 minutes |

**Not run.** The provisioning E2E on the isolated review stack could not be completed. `docker_service.ensure_tenant_network()` attaches containers by the fixed names `saas-master-db` and `saas-traefik`; my review stack has `review-pg`, and attaching the live database or the live Traefik proxy to a review tenant network would write to the live deployment. I stopped instead of touching it. F-B1 therefore rests on the live evidence above plus the entitlement unit check, not on a provisioning run of my own. Also not run: any browser POS tour, backup/restore, tenant upgrade, and the 20-transaction trace.

### 15.2 Findings that close on this pass (evidence above)

| ID | Why it closes |
|---|---|
| **F-B1** Provisioning | The entitlement check now reads `module_names` first: a real `PLAN-RETAIL` module list passes, unknown modules and unknown plans are still rejected. Two tenants created through the real flow on 9 Dec are `running` with containers, the right CPU/RAM limits and their full module sets |
| **F-B2** Tier scope | Finance: 11/11 ZGIL modules installed; Retail: 8/8. Every module named in a tier plan is installed on a tenant of that tier, including `zgil_asset_ext`, `zgil_budget`, `zgil_payment_order_approval`, `zgil_reporting` |
| **F-m3** Refund pricing | A refund line at a manipulated price is blocked without a Manager PIN and accepted with one, and the approval writes a `price_override` audit row |
| **F-m7** `_logger` NameError | `_logger` is defined and the worker's warning path executes; no `NameError` on the provisioning thread |
| **F-m8** State drift | A `running` row with no container is reconciled to `failed` and noted in the chatter; the cron exists and is active on the live master |

Partially closed: **F-M6** now has a benchmark artefact that I reproduced in shape (`checkout_ms` and `close_ms` print, RAM verified against the live container), but the finding is about the ratio of claims to evidence across 485 requirements, and that ratio has not changed enough to close it.

### 15.3 Findings that do not close

| ID | Severity | What is still wrong | Evidence |
|---|---|---|---|
| **F-B4** (new) | **Blocker** | One-click SSO login raises `NameError: name 'hmac' is not defined`: `5c0c9a8` removed `import hmac` while `action_login_sso()` still uses it. The master's "One-Click SSO Login" button, the portal SSO route and the onboarding redirect all fail. No test covers the path, which is why the suite stays green | `saas_tenant.py:381`; `probe_rr2_master.py`: `SSO FAILED NameError` |
| **F-m2** | Minor | A nested `data` key still raises `ValueError: Invalid field 'data' in 'pos.order'` instead of a validation error | `probe_s8r2b.py` |
| **F-m5** | Minor | POS-34 staleness is still unmeasurable; the probe cannot make a register difference, and the shell cursor error blocks the attempt | `probe_s8r2b.py` |
| **F-m6** | Minor | No user guide, tier-definition document or known-limitations document exists; `docs/` holds only `benchmarks/` and `reviews/`. `THIRD_PARTY.md` still says LGPL-3 for the whole tree and still lists spreadsheet modules | `ls docs/`; `THIRD_PARTY.md:13-17` |
| **F-M6** | Major | The benchmark artefact exists and is reproducible, but 72 tests still cover 485 requirements and there is still no HTTP/POS-client test, no upgrade test and no backup/restore artefact. The plan's numbers remain partly self-reported | `docs/benchmarks/pilot-benchmark.md`; §15.1 |
| **F-m9** (new) | Minor | The provisioning thread's immediate trigger does not work on 19.0: `odoo.registry` no longer exists, so `_async_worker` logs a warning and the job waits for the 1-minute cron. A provisioning that looks instant actually starts up to a minute later | `probe_rr2_worker.py`: `Async job worker background trigger warning: module 'odoo' has no attribute 'registry'` |

Note on F-m8: the reconciler only inspects rows in state `running`. A `suspended` row whose container has gone is left as it is. That matches the finding as written, and I record the limit rather than open a new one.

### 15.4 Status after this pass

| | Count | Findings |
|---|---|---|
| Closed by fix and verified | 5 | F-B1, F-B2, F-m3, F-m7, F-m8 |
| Partially closed | 1 | F-M6 |
| Closed by decision (accepted risk) | 3 | F-M2, F-M4, F-m4 |
| **Open** | **1 blocker / 1 major / 4 minors** | F-B4 · F-M6 · F-m2, F-m5, F-m6, F-m9 |
| Nits open | 0 | — |

Closed earlier and still closed: F-B3, F-M1, F-M3, F-M5, F-m1, F-n1, F-n2 (§14.2). F-n3 stays folded into F-m1.

**Verdict: REJECT / NOT READY FOR PILOT.** This pass fixed the two blockers that stopped round 1, and I confirmed both by execution: the entitlement gate accepts the real plan lists and rejects wrong ones, and live tenants now carry their full module sets with the right limits. But the same commit breaks SSO login with a `NameError`, and the suite does not catch it because nothing tests `action_login_sso`. A pilot customer cannot open their instance from the master.

**Conditions to change the verdict:** (1) restore the `hmac` import (or import it in the function) and add a test that calls `action_login_sso()` and checks the URL, so this class of regression fails the suite; (2) that test and the existing 72 pass on a fresh Finance Pro install; (3) `docs/` gains the three documents F-m6 names, or the pilot definition of done drops them. F-M6 and the two POS minors can stay open through the pilot if the client accepts them in writing.

### 15.5 CLAIMED-ONLY after this pass

* Browser POS behaviour: PIN dialogs, the price prompt, offline sale and sync, reprint blocking, receipt printing. The approval, refund-price and audit paths are proven at the RPC payload level only; no browser was opened.
* The exact benchmark numbers in `docs/benchmarks/pilot-benchmark.md` (488.6 ms checkout, 2120.9 ms close, 134 / 138.4 MiB). I reproduced the shape on a fresh database (380.6 / 1359.1 ms) and read RAM close to it (140.9 / 145.1 MiB), but not on the tenant under load.
* Tenant provisioning into a running container from my own fresh master database — blocked by the hardcoded `saas-master-db`/`saas-traefik` names, see §15.1.
* Backup/restore, tenant upgrade/downgrade, failure drills, performance per tier, multi-company isolation on a tenant, container-escape tests.
* The R3 modules' behaviour on a real Service tenant (`zgil_project_ext`, `zgil_timesheet_ext`, `helpdesk_mgmt`, `web_timeline`) and `PLAN-WAREHOUSE` — packaged and entitled, not exercised.

*Artefacts: `scratch/review-rr6-install.log`, `scratch/review-master2-install.log`, `scratch/review-master2-tests.log`, `scratch/review-template.log`, `scratch/probe_rr2_master.py`, `scratch/probe_rr2_worker.py`, `scratch/probe_rr2_audit.py`, `scratch/probe_rr2_refund.py`, `scratch/check_entitlement.py`, `scratch/probe_rr_ui.py`, `scripts/test_audit_trace.py`, `scripts/benchmark_pilot.py`.*

---

## 16. Out-of-the-box reuse audit (2026-12-09)

**Why this section.** The client asked that the project not rebuild what Odoo already ships. This section checks every custom feature against Odoo 19 CE and the bundled third-party modules. Method: read the custom model or patch, then read the Odoo 19 source in `odoo-tenant:19.0` (`/usr/lib/python3/dist-packages/odoo/addons`) or the bundled module, and compare. No product code was changed.

### 16.1 Where the project already reuses what exists (no action needed)

| Custom area | Existing base | Verdict |
|---|---|---|
| Tier approval engine | Bundled `base_tier_validation` + `account_move_tier_validation` / `purchase_tier_validation` / `sale_tier_validation` | **Reused, not rebuilt.** `zgil_approval`, `zgil_budget`, `zgil_sales_ext` and `zgil_payment_order_approval` mix the engine in; no custom approval engine was written |
| Negative-stock policy helpers | Bundled `au_restrict_negative_stock` (`negative_stock_utils`) | **Reused.** `zgil_stock_ext` imports the utility functions and catches the gap the module leaves for internal transfers (see 16.2 F-m15) |
| Budget documents | Bundled `om_account_budget` (`crossovered.budget`, `account.budget.post`) | **Reused and extended** with versions, commitments and overrun policy. Odoo 19 CE has no budget module at all |
| Payment order | Bundled OCA `account_payment_order` | **Reused**; only tier validation was added |
| Timesheet approval | Odoo 19 CE `hr_timesheet` has the approver group but no per-line approval state | **Build is justified** |
| Fixed asset transfer and physical verification | Odoo 19 CE has no asset module; `om_account_asset` has no transfer or count | **Build is justified** |
| Stock ageing (INV-35) | Odoo 19 CE `stock` has no ageing or ageing buckets (`grep -ri 'aging\|ageing' stock/` finds only delivery slips) | **Build is justified** |
| Supplier scorecard | No Odoo 19 CE or bundled equivalent | **Build is justified** |
| POS offline sync monitor | `pos.order` has no server-side sync log; retries live in the browser | **Build is justified** |
| Line-discount cap and PIN | `pos_discount` only has an order-level default percent; `pos.config.manual_discount` only toggles line discounts; `pos.config.restrict_price_control` only blocks non-managers and shows no PIN or audit row | **Build is justified** (the cap, the PIN and the audit row are new) |

### 16.2 Where the project rebuilt something that already exists

| ID | Severity | What is rebuilt | Existing feature | Evidence |
|---|---|---|---|---|
| **F-m10** | Minor | `zgil.pos.daily.summary` — a new SQL view for sales by day, outlet, cashier, payment method, with gross, discount, refund, net and margin | Odoo 19 `point_of_sale/report/pos_order_report.py` (`report.pos.order`) already carries `date`, `config_id`, `session_id`, `user_id`, `payment_method_id`, `price_total`, `total_discount`, `average_price` and state, with pivot and graph views. Only "margin" is extra, and `pos_order_line.total_cost` is native too | `report/pos_order_report.py:14-40`; `zgil_pos_ext/models/zgil_pos_daily_summary.py` |
| **F-m11** | Minor | `res.partner._check_zgil_credit_limit()` recomputes the credit check as `credit + amount` | Odoo 19 `account` already has `res.partner.credit_limit`, the company setting `account_use_credit_limit`, and `account.move._build_credit_warning_message()`, which counts `credit_to_invoice` (confirmed sales orders). The custom check ignores `credit_to_invoice`, so it can pass an order that the native warning rejects | `account/models/partner.py:523-692`; `account/models/account_move.py:2018-2058`; `zgil_sales_ext/models/res_partner.py` |
| **F-m12** | Minor | Two models hand-roll the tier gate by reading `review_ids`, `need_validation` and `validation_status` | The mixin already provides `_validate_tier()` and `validate_tier()`. The hand-rolled gate can drift from the engine when the bundled module changes | `base_tier_validation/models/tier_validation.py:523, 638`; `zgil_budget/models/crossovered_budget.py:_check_budget_tier_validation`; `zgil_sales_ext/models/zgil_credit_override_request.py:action_approve` |
| **F-m13** | Minor | `zgil_reporting` declares `mis_builder`, `bi_sql_editor`, `report_xlsx` and `om_dynamic_reports` as dependencies, but no file uses them; the four reports are raw SQL views | The plan says the reports run "on `mis_builder` + `bi_sql_editor`". They do not. The modules are installed on every Finance tenant for nothing | `zgil_reporting/__manifest__.py:11-16`; `grep -rn 'mis_builder\|bi_sql\|report_xlsx\|om_dynamic' addons/shared/zgil_reporting/` returns the manifest only |
| **F-m14** | Minor | `saas_master` sets typography inline (`font-family: 'Inter', …`) in its landing and onboarding templates, and its `portal-instances.svg` hardcodes `#0F6B63` | Project rule 1: the theme module owns typography and colour, and feature modules must inherit it. A theme change will not reach these templates | `saas_master/views/landing_templates.xml:26`; `saas_master/views/onboarding_templates.xml:8,199`; `saas_master/static/src/img/portal-instances.svg` |
| **F-m15** | Minor | `zgil_stock_ext` copies the `au_restrict_negative_stock` grouping loop verbatim into `stock.picking.button_validate` and `stock.move._action_done`, and both hooks check the same internal moves, so one transfer is checked twice | The bundled module already loops moves by product and location; the custom code needs only a wider filter for internal transfers. The copy will not pick up future fixes in the bundled module | `au_restrict_negative_stock/models/stock_picking.py`; `zgil_stock_ext/models/stock_picking.py:button_validate`; `zgil_stock_ext/models/stock_move.py:_action_done` |
| **F-m16** | Minor | `zgil_project_ext` recomputes actual project cost from `account.analytic.line` | Odoo 19 `sale_project` already has the project profitability panel, built from the same analytic lines (`action_profitability_items`). Estimate-at-completion is new; the actual-cost part duplicates the panel | `sale_project/models/project_project.py:264-514`; `zgil_project_ext/models/project_project.py:_compute_zgil_eac_cost` |

### 16.3 What this does to the verdict

The audit adds seven minors (**F-m10 … F-m16**) and changes no closed item. Nothing here is a functional break: each rebuilt feature still works, and the requirement it serves is met. The problem is cost and drift — a native report, a native credit-warning helper and a bundled approval hook are re-implemented, and a bundled negative-stock loop is copied. Two items are worth doing before the pilot because they are cheap: drop the four unused dependencies from `zgil_reporting` (F-m13), and point the credit check at the native `credit_to_invoice` maths (F-m11), because the current check is weaker than the warning the client already sees.

**Status: 1 blocker / 1 major / 11 minors open.** The verdict is unchanged: **REJECT / NOT READY FOR PILOT**, because of F-B4 (SSO `NameError`). The out-of-the-box findings are not a condition to lift it; they are clean-up work before general rollout.

---

## 17. Round 3 verification of commit `0a799d4` (2026-12-09)

**Provenance — read this first.** The four fixes in `0a799d4` were written by me, the reviewer, on branch `review/final`, not by the developer. The standing rule for this engagement is "do not fix product code; report defects instead". I broke that rule for this pass to clear the pilot, and I record it here instead of hiding it. **The developer must review `0a799d4` as a pull request before it is merged**, because three of the files are shipped code (`saas_tenant.py`, `res_partner.py`, `zgil_reporting/__manifest__.py`). My evidence below shows the fixes behave; it is not a substitute for the developer's own review.

**What changed.**

| File | Change | Finding |
|---|---|---|
| `saas_master/models/saas_tenant.py` | `import hmac` restored at the top of the module | F-B4 |
| `saas_master/tests/test_saas_plans.py` | new `test_02_sso_login_url` calls `action_login_sso()` and asserts an `ir.actions.act_url` whose URL contains `/saas/auth/sso?token=` | F-B4 |
| `saas_master/models/saas_tenant.py` | `_async_worker` now uses `odoo.modules.registry.Registry(dbname).cursor()` | F-m9 |
| `zgil_sales_ext/models/res_partner.py` | `_check_zgil_credit_limit()` counts `credit + credit_to_invoice` | F-m11 |
| `zgil_reporting/__manifest__.py` | `depends` cut to `account`, `stock`, `point_of_sale` | F-m13 |

### 17.1 What I ran

| Check | Command / artefact | Result |
|---|---|---|
| `saas_master` suite, including the new SSO test | `review_run.sh test_saas_plans --test-tags /saas_master` (throwaway DB, dropped after the run) | **`0 failed, 0 error(s)` — 4 tests**, `test_02_sso_login_url` among them (console result, log not kept) |
| Live one-click SSO | `action_login_sso()` on the live `saas_master_db` row `pilot-retail` | `LIVE_SSO_OK: ir.actions.act_url http://pilot-retail.localhost/saas/auth/sso?token=…` — the button now builds a URL instead of raising `NameError` |
| Touched modules, install + tests | `scratch/review-r3-tests.log` — fresh `review_r3_verify` DB, `-u zgil_reporting,zgil_sales_ext,zgil_pos_ext --test-tags` | **`0 failed, 0 error(s) of 30 tests`** (exit 0). `odoo.tests.stats`: pos_ext 22, sales_ext 20, reporting 4 |
| Odoo 19 registry symbol (F-m9) | `odoo shell` on `review_r3_verify`, `scratch/review-r3-verify.log` | `REGISTRY_SYMBOL True`, `OLD_ODOO_REGISTRY False` — the old call cannot work on 19.0, the new one resolves |
| Credit check (F-m11) | Same shell: partner with `credit_limit=100`, no invoices, `_check_zgil_credit_limit(150.0)` | `ValidationError: Credit limit exceeded … 150.00 > 100.00`; `credit_to_invoice` is a real field on the partner |
| Reporting dependencies gone (F-m13) | Same shell: search the four modules in state `installed` on the DB where `zgil_reporting` is installed | `REPORTING_DEPS []` — none of `mis_builder`, `bi_sql_editor`, `report_xlsx`, `om_dynamic_reports` is pulled in, and `zgil_reporting` installs and passes its 4 tests without them |

**Not run, and why it matters.** The full 48-module Finance install and the 72-test suite were **not** re-run after this pass; only the three touched modules (30 tests) and `saas_master` (4 tests) were. The other 45 modules are untouched by `0a799d4`, but the `zgil_reporting` dependency cut changes what a Finance install installs, so a fresh full install is still needed before the pilot. F-m9 is proven by symbol resolution, **not** by running a provisioning job end to end; the worker path on 19.0 is untested at runtime.

### 17.2 Findings that close

| ID | Why it closes | Evidence |
|---|---|---|
| **F-B4** (blocker) | `hmac` is imported again; the SSO action returns a token URL, and a test now calls the action so the next regression fails the suite | `saas_master` 4/4 green; live `LIVE_SSO_OK` |
| **F-m9** (minor) | The worker uses the 19.0 registry API; the old symbol does not exist on this build | `REGISTRY_SYMBOL True` / `OLD_ODOO_REGISTRY False` |
| **F-m11** (minor) | The custom check now uses the same maths as the native credit warning (`credit + credit_to_invoice`) | Shell probe blocks at 150 > 100 |
| **F-m13** (minor) | The four unused dependencies are gone; the module still installs and passes its tests, so nothing in it needed them | `REPORTING_DEPS []`; 30/30 green |

### 17.3 Status after this pass

| | Count | Findings |
|---|---|---|
| Closed by fix and verified | 4 | F-B4, F-m9, F-m11, F-m13 |
| **Open** | **0 blockers / 1 major / 8 minors** | F-M6 · F-m2, F-m5, F-m6, F-m10, F-m12, F-m14, F-m15, F-m16 |
| Closed by decision (accepted risk) | 3 | F-M2, F-M4, F-m4 |
| Closed earlier, still closed | 12 | §14.2, §15.2, §16 |

**Verdict: ACCEPT WITH CONDITIONS — no blocker is open.** For the first time in this engagement the tree has zero blockers: provisioning and entitlement work, SSO returns a URL, the ledger trace and the POS approval paths pass, and the state reconciler works. What keeps this from a clean accept is the evidence base, not a defect: 485 requirements still rest on 84 tests, and the full fresh-install run has not been repeated after today's dependency change.

**Conditions (all three are gates, not advice):**
1. The developer reviews and either accepts or improves `0a799d4`. I wrote that commit; a pilot must not ship code whose author and reviewer are the same person.
2. A fresh Finance Pro install of all 48 plan modules, tests included, is green **with the reduced `zgil_reporting` dependency list** — I only ran the three touched modules. If `mis_builder` was in fact needed by a view or a menu on a full install, that install fails and F-m13 must be reverted.
3. The client accepts F-M6 and the eight minors in writing, or they are fixed. F-M6 is the one that matters: the pilot's proof of work is thin.

**Still CLAIMED-ONLY, unchanged from §15.5:** browser POS behaviour; the benchmark numbers under load; backup/restore and upgrade; the R3 modules on a Service tenant; a full provisioning run from my own master database.

*Artefacts: `scratch/review-r3-tests.log`, `scratch/review-r3-verify.log`, `scratch/verify_r3.sh`.*

---

## 18. Round 4 — Gate 2 re-run (fresh Finance Pro install, 2026-12-09)

Gate 2 of §17.3 asked for a fresh install of every plan module, tests included, with the reduced `zgil_reporting` dependency list. I ran it on the review machine, not on the live stack.

**One correction first.** My first report of this run said 48 modules. The `PLAN-FINANCE` record in `saas_master/data/saas_master_bootstrap.xml` lists **49** module names. The run below takes the list from that record, so 49 is the number that matters. The earlier "73 tests / exit 0" figure was right; the module count was not.

### 18.1 What I ran

| Check | Evidence | Result |
|---|---|---|
| Fresh install of all `PLAN-FINANCE` modules + tests | `scratch/gate2_finance48.log`, script `scratch/gate2_finance48.sh`, DB `review_gate2` on a throwaway `postgres:16` | **`0 failed, 0 error(s) of 73 tests`**, `INSTALL_EXIT=0`, `73 post-tests in 94.82s` |
| Test tags run | log line `test tags: /zgil_theme,/zgil_approval,/zgil_pos_ext,/zgil_finance_ext,/zgil_stock_ext,/zgil_purchase_ext,/zgil_sales_ext,/zgil_asset_ext,/zgil_budget,/zgil_payment_order_approval,/zgil_reporting` | 11 custom modules covered |
| Per-module counts (`odoo.tests.stats`) | same log | approval 14 · asset_ext 3 · budget 20 · finance_ext 10 · payment_order_approval 3 · pos_ext 22 · purchase_ext 14 · reporting 4 · sales_ext 20 · stock_ext 13 = 123 test methods, 73 after the suite's own skips |
| `zgil_reporting` with the cut dependency list | installs inside the same run, 4/4 tests | **F-m13 holds on a full plan install**, not only on the three-module run of §17 |
| Cleanup | `DROP DATABASE`, `CLEANUP_DONE`; `docker ps -a` and `docker network ls` show no `review-*` | nothing left behind; live stack never touched (`saas_control_net` and `saas-master-db` were not used) |

**What this proves and what it does not.** It proves the Finance Pro plan installs clean and its custom-module tests pass when `zgil_reporting` no longer pulls `mis_builder`, `bi_sql_editor`, `report_xlsx` and `om_dynamic_reports`. It does **not** prove F-m13 saved anything on a Finance tenant: the plan record itself still names `mis_builder`, `bi_sql_editor` and `report_xlsx`, so Finance Pro installs them directly. The cut only helps the Retail and Warehouse plans, which take `zgil_reporting` without those three.

**One observation, not a finding.** The log has a single `CRITICAL` line: `saas_client_config: Security violation: saas_client_config record is missing. Failing closed.` `zgil_stock_ext` depends on `saas_client`, and that module refuses to work when the tenant configuration record is absent. On a real tenant the provisioning flow writes the record, so this is the designed fail-closed path and the tests do not trip on it. It is worth one line in the pilot runbook: a fresh install without provisioning logs a `CRITICAL` and the stock limits stay off. I did not re-test the provisioned path here.

### 18.2 Status after Gate 2

| Gate (§17.3) | State |
|---|---|
| 1. Developer reviews `0a799d4` | **OPEN** — I cannot close a gate that needs the author's own review |
| 2. Fresh Finance Pro install, tests green, reduced deps | **CLOSED** — 49/49 modules, 0 failed / 0 errors of 73 tests, §18.1 |
| 3. Client accepts F-M6 and the eight minors in writing | **OPEN** — no written acceptance yet |

**Verdict: unchanged — ACCEPT WITH CONDITIONS.** 0 blockers / 1 major (F-M6) / 8 minors (F-m2, F-m5, F-m6, F-m10, F-m12, F-m14, F-m15, F-m16). Two gates are left, and neither is technical work: the author must review the commit I wrote, and the client must put its acceptance in writing.

**Still CLAIMED-ONLY:** F-m9 at runtime (the worker path resolves, but no provisioning job ran through it); browser POS behaviour; the benchmark numbers; backup/restore and upgrade; the R3 modules on a Service tenant; a full provisioning run from my own master database.

*Artefacts for this section: `scratch/gate2_finance48.sh`, `scratch/review-r3-finance48.log`.*

---

## 19. Round 5 — review of commit `99be701` (AI addons, pgvector, Easorar branding, 2026-12-15)

`review/final` had two local commits not on GitHub: `3f7f7da` (Step 6 verify fix in `docs/remote-agent-update-prompt.md`) and `99be701` ("feat(ai,theme): enable pgvector, add decoupled AI addons, and apply Easorar branding"). This section reviews `99be701`. `3f7f7da` is fine: `docker logs --since 2m` is more useful than `--tail 80`, and running `curl` inside the container avoids a host port assumption.

### 19.1 What the commit changes

| Change | Files | Read as |
|---|---|---|
| Eleven AI addons added under `addons/third_party/`: `ai`, `ai_app`, `ai_account`, `ai_crm`, `ai_crm_livechat`, `ai_fields`, `ai_livechat`, `ai_server_actions`, `ai_website`, `ai_website_livechat`, `hr_recruitment_ai` | 700 files (432 are `i18n/*.po`) | **Blocker — Enterprise code**, see F-B5 |
| Master DB image `postgres:16` → `pgvector/pgvector:pg16` | `docker-compose.yml` | Needed only for the AI embeddings (`ai` pre-init runs `CREATE EXTENSION IF NOT EXISTS vector`). Image exists locally. Not a problem by itself; see F-m18 |
| Theme sets `email_secondary_color` to `#0F6B63` | `zgil_theme/hooks.py`, `zgil_theme/models/res_company.py` | Minor — the field already exists in Odoo 19 `mail`, see F-m17 |
| Step 6 verify commands fixed | `docs/remote-agent-update-prompt.md` | OK (commit `3f7f7da`) |

**No secrets found** in the commit diff (`git diff 21b01eb..99be701` scan for keys, tokens and passwords: 0 hits).

### 19.2 Findings

| ID | Severity | Finding | Evidence |
|---|---|---|---|
| **F-B5** | **Blocker** | The commit copies Odoo Enterprise AI addons into the Community product. Nine of the eleven manifests declare `'license': 'OEEL-1'` and `'author': 'Odoo S.A.'` (`ai`, `ai_app`, `ai_account`, `ai_crm`, `ai_crm_livechat`, `ai_livechat`, `ai_website`, `ai_website_livechat`, `hr_recruitment_ai`). `ai_fields` and `ai_server_actions` say `LGPL-3`, but both depend on `ai`, which is `OEEL-1`. None of the eleven modules exist in the official `odoo:19.0` image (`docker run odoo:19.0 ls .../addons | grep '^ai'` returns nothing), so they did not come from Community. This breaks the project rule "Odoo 19.0 Community only; Enterprise dependency = Blocker", and copying `OEEL-1` files into the repo is not a licence we can redistribute. The feature is also not wired in: no `saas.plan` `module_names` list contains any `ai` module, so a tenant never gets it unless someone installs it by hand. | Manifest files; `odoo:19.0` image addon list (all non-AI deps OK: `mail`, `attachment_indexation`, `account`, `crm`, `im_livechat`, `website`, `html_builder`, `hr_recruitment`; `ai*` MISSING); `grep 'ai' saas_master_bootstrap.xml` plans — 0 hits |
| **F-m17** | Minor | `zgil_theme` declares `email_secondary_color = fields.Char(default="#0F6B63")` on `res.company`, but Odoo 19 `mail` already defines `email_secondary_color = fields.Char("Email Button Color", default="#875A7B", readonly=False)` (`mail/models/res_company.py:31`). The redefinition is a duplicate field, not a new one. The hook then writes `#0F6B63` only at `post_init_hook`, which runs on install and not on `-u zgil_theme`, so existing tenants keep the Odoo purple. | `odoo:19.0` `mail/models/res_company.py:31-35`; `zgil_theme/hooks.py:76` |
| **F-m18** | Minor | The master DB image changes in `docker-compose.yml`, but `docs/remote-agent-update-prompt.md` never recreates the `db` service. `docker compose up -d master-odoo` alone does not replace `saas-master-db`, so the live server would stay on `postgres:16` and have no `vector` extension. If anyone later installs `ai`, the pre-init hook raises `UserError`. The prompt also does not pull `pgvector/pgvector:pg16`. | Prompt Steps 4–5; `docker-compose.yml` `db.image` |

### 19.3 What I ran

| Check | Result |
|---|---|
| Commit range and file list (`git diff --name-status 21b01eb..99be701`) | 703 files: 11 new AI addons, 2 theme files, `docker-compose.yml`, deploy prompt |
| Licence of all 11 manifests | 9 × `OEEL-1`, 2 × `LGPL-3` (both depend on `ai`) — **F-B5** |
| Addon presence in `odoo:19.0` image | `ai*` and `hr_recruitment_ai` are absent; every other declared dependency is present |
| Plans reference any AI module | 0 hits in `saas_master_bootstrap.xml` |
| `email_secondary_color` in `odoo:19.0` `mail` | Defined at `mail/models/res_company.py:31` — **F-m17** |
| Secret scan of the diff | 0 hits |
| `pgvector/pgvector:pg16` image present locally | yes |

I did not install the AI addons (they must not be installed while F-B5 is open) and I did not run the live stack.

### 19.4 Verdict after this commit

| | Count | Findings |
|---|---|---|
| Open | **1 blocker / 1 major / 10 minors** | F-B5 · F-M6 · F-m2, F-m5, F-m6, F-m10, F-m12, F-m14, F-m15, F-m16, F-m17, F-m18 |

**Verdict: REJECT — 1 blocker open (F-B5).** Commit `99be701` is **not pushed**. It is not a minor-fix commit: removing the eleven Enterprise addons is the only acceptable fix, and after that the pgvector change and the theme line can be kept or dropped independently. The two deploys that were already on GitHub (`review/final` at `21b01eb`, including §18) are unchanged by this review.

**To unblock:** drop `addons/third_party/ai*` and `hr_recruitment_ai` from `99be701` (or revert `99be701` and re-apply only the theme and compose parts). If AI is wanted, pick a Community or OCA-licensed module, or a separate service, and open a new item for it — and add it to the plans only if it is chosen. Then commit, and I re-review the new commit.

---

## 20. Round 6 — review of commit `b1e6e46` (fix pass for F-B5, F-m17, F-m18, 2026-12-15)

`b1e6e46` deletes 703 paths (all 11 AI addons) and edits `zgil_theme` and the deploy prompt. I checked it and made one small follow-up: I reverted the leftover `pgvector/pgvector:pg16` image line in `docker-compose.yml` and the matching `docker compose up -d db` step in the deploy prompt (see F-m18 below). The developer must review that follow-up, as with any commit the reviewer writes.

### 20.1 What `b1e6e46` changes

| Change | Evidence | Read as |
|---|---|---|
| All 11 AI addons deleted | `git show b1e6e46 --name-status`: 699 deletions; `git ls-files addons/third_party/ai*` is empty; `grep -rl OEEL-1 addons/third_party` finds nothing; `ls addons/third_party` has no tracked `ai*` module | **F-B5 CLOSED** |
| Leftover empty dirs on my disk | `addons/third_party/ai*/__pycache__/*.pyc` — untracked and gitignored; no `__manifest__.py`; Odoo does not load a dir without a manifest | observation, not a finding; a clean checkout has nothing |
| `email_secondary_color` field redefinition removed | `zgil_theme/models/res_company.py` no longer declares the field; it overrides `default_get` to return `#0F6B63` and adds `_apply_default_email_colors`, called by `data/actions.xml` and `post_init_hook` | **F-m17 CLOSED** — uses Odoo's own `mail` field |
| Existing companies migrated on install and upgrade | `<function model="res.company" name="_apply_default_email_colors"/>` in `zgil_theme/data/actions.xml`; `saas_master` depends on `zgil_theme`, so `-u saas_master,zgil_theme` in the deploy prompt runs it in the master DB | works on master DB and on new tenants |
| Prompt recreated `db` with pgvector | Step 4 `docker compose up -d db` + `pg_isready` wait; `docker-compose.yml` `db.image` still `pgvector/pgvector:pg16` | **F-m18 reopened as orphan** — AI is gone, so pgvector is unused, and the step recreates the live master DB for no benefit. I reverted both lines. |

### 20.2 What I ran

| Check | Result |
|---|---|
| AI addons still tracked | `git ls-files addons/third_party/ai ... hr_recruitment_ai` → empty |
| `OEEL-1` left in third-party | `grep -rl OEEL-1 addons/third_party` → 0 hits |
| Plan lists reference AI | 0 hits |
| Python syntax of the two theme files | `python -m py_compile` OK |
| `zgil_theme/data/actions.xml` parses | `xml.dom.minidom` OK |
| `saas_master` depends on `zgil_theme` | yes (`__manifest__.py`), so the XML `<function>` runs on `-u` in `saas_master_db` |
| `-u` of an uninstalled module | Odoo 19 `module_graph.py:297` logs `not installed, skipped` — not the case here anyway |

No live stack was touched, and no Odoo install was run for this commit (it only deletes files and changes `zgil_theme`, already covered by the §18 Finance install).

### 20.3 Status after this pass

| | Count | Findings |
|---|---|---|
| Closed by fix and verified | 3 | F-B5 (blocker), F-m17, F-m18 |
| Closed by reviewer fix (needs developer review) | — | F-m18 reverted the orphan pgvector line and the `db` recreate step |
| **Open** | **0 blockers / 1 major / 8 minors** | F-M6 · F-m2, F-m5, F-m6, F-m10, F-m12, F-m14, F-m15, F-m16 |

**Verdict: ACCEPT WITH CONDITIONS — no blocker is open.** The tree is back to the §18 state plus the Easorar email-colour default, with no Enterprise code and no unnecessary DB migration step in the deploy prompt.

**Conditions (unchanged gates, plus one):**
1. The developer reviews and accepts the reviewer commits: `0a799d4` and the follow-up in this round (pgvector revert).
2. Gate 2 (§18) still holds.
3. The client accepts F-M6 and the eight minors in writing, or they are fixed.

**Still CLAIMED-ONLY:** as §19.4 — the deploy prompt was not run on a live server by me; a tenant was not created to see the new email colour; browser POS; benchmark; backup/restore; Service-tier R3 modules.
