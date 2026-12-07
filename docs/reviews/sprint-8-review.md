# Sprint 8 Review — POS Depth, Stock Discrepancy & Reporting

**Reviewed by:** tester/reviewer agent
**Date:** 2026-12-07
**Platform state at review:** development, no active or provisioned tenant (owner-confirmed)

## 1. Reviewer's current comment on Sprint 8

> **Verdict: REJECT — 2 blockers / 1 major / 2 minors / 0 nits.**

Sprint 8's *controls* are the first ones in this project that are implemented **only in the POS
browser layer**. POS-18 (cashier discount cap) and POS-71 (override log) live entirely in
`pos_controls.js`; the server has no equivalent check, so the RPC that the POS itself calls
(`pos.order.sync_from_ui`) accepts a 50 % discount while the cap is 10 %. POS-40/POS-42 are
server-side and work, but the flag that switches them off (`zgil_is_offline_sync`) is written
straight out of the client payload — the same class of bypass the project already fixed for the
PRC-09 revision lock and the POS offline context.

The good news: the suite is green (63/63), the cash-variance approval rights are correct, the sync
failure monitor actually records a failed sync with its error, and the new reports install in a
Finance Pro database. What is missing is *server-side enforcement*, *record rules* on the new
models, and the new `zgil_reporting` module in a tenant plan.

**Note on the reviewed revision.** Sprint 8 is **not committed**. This review covers the working
tree on top of `b016441` (22 dirty/untracked paths: `zgil_pos_ext`, `zgil_stock_ext`,
`zgil_reporting`, `docker/Dockerfile.tenant`). The review therefore cannot bind to a commit hash;
the numbers below are for that exact tree on 2026-12-07. Commit the work before the next round so
the result is reproducible.

## 2. What was run

Fresh `review-pg` (postgres:16) + `review-net`, `addons/` mounted read-only, empty DBs. Docker
tester image `odoo-tenant:19.0` (Odoo 19 CE).

| Check | Command | Result |
|---|---|---|
| Full suite, 47-module Finance plan **+ `zgil_reporting`** | `-i <47 plan modules>,zgil_reporting --test-tags /zgil_…,/review` on `review_s8a` | **0 failed, 0 error(s) of 63 tests** (`scratch/review-s8a.log:2018`) — 55 Sprint 1–7 tests + 5 POS + 1 stock + 2 reporting |
| Server-side POS behaviour as a stock-enabled cashier | `odoo shell`, `scratch/probe_s8.py`, `probe_s8c.py`, `probe_s8d.py`, `probe_s8e.py` on `review_s8a` | see §3; three controls bypassable, three hold |
| Packaging | `grep -c zgil_reporting addons/shared/saas_master/data/saas_master_bootstrap.xml` | **0** — no plan installs the new module |

The retail E2E, `saas_master` and the 47-module install were re-verified in round 3 of Sprint 7
(`docs/reviews/sprint-7-review.md` §17) and are unchanged by this diff.

## 3. Findings

| ID | Severity | Area | Req | Finding | Evidence |
|---|---|---|---|---|---|
| **S8-B1** | **Blocker** | POS / Pricing | POS-18, POS-71 | The cashier discount cap exists **only in the browser**. `zgil_max_cashier_discount_pct` is defined in `pos_config.py` and read by `pos_controls.js`; nothing on the server compares an order line's discount to it. A POS cashier syncing directly through `pos.order.sync_from_ui` books a 50 % discount with the cap at 10 %, state `paid`, no approval and no `zgil.pos.audit.log` row — the override log is also JS-only, so the bypass leaves no trace. | `zgil_pos_ext/static/src/app/pos_controls.js:78-100`; `PROBE pos18-discount-50pct: order state=paid discount=50.0 total=50.00 is_offline=False` (`scratch/probe-s8c` run) |
| **S8-B2** | **Blocker** | POS / Stock | POS-40, POS-42 | The client payload disables both stock controls. `zgil_is_offline_sync` is a writable `pos.order` field, and core `_process_order` creates the order with `**order.items()`, so any key in the sync payload is written. `_check_zgil_online_stock_and_lots()` returns early when that field (or the context key) is set. | `pos_order.py:13-27` (skip), `pos_order.py:49-57` (`sync_from_ui`); `PROBE pos40-no-stock-plain: BLOCKED ValidationError … (POS-40)` vs `PROBE pos40-no-stock-payload-flag: SUCCEEDED state=paid is_offline=True`; `PROBE pos42-expired-lot-plain: BLOCKED` vs `PROBE pos42-expired-lot-payload-flag: SUCCEEDED state=paid is_offline=True` (`scratch/probe_s8d.py`) |
| **S8-M1** | **Major** | Packaging | INV-35, CSH-12, RPT-20 | `zgil_reporting` is copied into the tenant image (`docker/Dockerfile.tenant:29`) but is **not referenced by any `saas_plan` record**. A tenant provisioned from PLAN-RETAIL or PLAN-FINANCE never gets the module, so the Sprint 8 reports are unreachable even though the module installs and its tests pass. | `grep -c zgil_reporting saas_master_bootstrap.xml` → 0; module absent from all five plan `module_names` lists |
| **S8-m1** | Minor | Security | POS-69, POS-61, RPT-20 | The new models (`zgil.pos.sync.log`, `zgil.pos.daily.summary`, `zgil.stock.ageing.report`, `zgil.cash.position.report`, `zgil.management.kpi`) have ACLs but **no `ir.rule`**. In a multi-company database a POS user reads every company's sync failures and sales summary, and an accountant reads every company's KPIs. | `security/ir.model.access.csv` in both modules; `grep -rn ir.rule` returns nothing |
| **S8-m2** | Minor | Test coverage | POS-42 | The expired-lot control is never exercised through the sync path: `test_08_pos42_expired_lot_blocked` calls `config.zgil_check_online_stock_and_lots()` directly. The end-to-end path is currently shadowed by POS-40 (a lot product with no stock is blocked for stock before expiry is ever checked), so a regression in the expiry branch would not fail the suite. | `test_zgil_pos_ext.py:329-353` |

## 4. What held up (verified, not read)

* **Suite green**: 63/63, including the 55 tests accepted for Sprints 1–7 and the 8 new Sprint 8
  tests; no Sprint 1–7 regression from the POS/stock/reporting diff.
* **POS-34 rights separation**: a POS cashier gets `AccessError` on both
  `action_approve_cash_variance()` and a direct write of `zgil_variance_approved_by`; a POS Manager
  approves successfully and the close then passes.
* **POS-40/POS-42 plain path blocks**: zero-stock storable → `ValidationError` "Insufficient stock
  … (POS-40)"; expired lot → blocked. The **context** bypass is closed by the existing M-5 strip in
  `zgil_stock_ext/models/pos_order.py:7-15` (the probe with `zgil_offline_pos_sync=True` still
  blocks) — only the payload-field route remains open.
* **POS-69 monitor works**: a blocked sync raises to the client *and* writes one
  `zgil.pos.sync.log` row with `state=failed`, the real error text and the order reference
  (`before=0 after=1`, `scratch/probe_s8e.py`).
* **POS-61 aggregation**: one sale (100.00) plus one refund (-40.00) yields `net_sales=60.00`,
  `refund_total=40.00`; the view installs and is menu-wired.
* **INV-20**: the discrepancy fields install and the report action resolves; the module upgrades
  cleanly (`test_06` passes).
* **Reporting models**: INV-35 buckets, CSH-12 cash position and RPT-20 KPIs install and return
  rows on a real chart of accounts (`test_01`, `test_02`).

## 5. Still unverified

* **POS browser behaviour** (manager PIN dialog, discount prompt, price-override prompt, `pay()`
  guard). Project rules forbid the live preview; no headless Puppeteer run was made for Sprint 8,
  so the JS paths are reviewed by reading only.
* **Warehouse Pro Tier** (`quality_control_oca`, `quality_control_stock_oca`, `stock_landed_costs`)
  — not present in the tree, not reviewed.
* **Release 2 gate** (1 GiB pilot, updated RAM table) — not run.
* **POS-34 approval invalidation**: an approval recorded before the cash count is changed is not
  reset; behaviour after a recount was not exercised.
* **POS-18 positive control** (a manager's discount above the cap succeeding without a PIN) is a
  browser-only path and was not exercised.

## 6. Fix tickets (round 2)

1. **[S8-B1]** Enforce the cashier cap on the server: in `pos.order` / `pos.order.line` creation
   (both `_process_order` and `create`), reject a line whose discount exceeds
   `config.zgil_max_cashier_discount_pct` unless a manager approval is presented and recorded; write
   the `zgil.pos.audit.log` override row from that server path so an RPC bypass cannot be silent.
   The JS check stays as the UI prompt.
2. **[S8-B2]** Strip `zgil_is_offline_sync` (and any other control flag) from the sync payload at
   the `sync_from_ui` boundary, the same way `zgil_stock_ext` strips the offline context key; set it
   server-side only for genuinely offline replays. Add a regression test that goes through
   `sync_from_ui`.
3. **[S8-M1]** Add `zgil_reporting` to the plan(s) that should ship it and prove it reaches
   `installed` from the plan list.
4. **[S8-m1]** Add `ir.rule` company rules (and, for the POS sets, an allowed-warehouse/company
   rule) to the five new models.
5. **[S8-m2]** Add an end-to-end expired-lot test on a product that has stock.

## 7. Re-review checklist (round 2)

1. Commit the Sprint 8 tree first; record the commit hash in this file.
2. Fresh DB, `-i <47 plan modules>,zgil_reporting --test-tags /zgil_…,/review` → expect
   **63 + new tests, 0 failed, 0 errors**.
3. Re-run `scratch/probe_s8c.py` and `scratch/probe_s8d.py`: the 50 % discount and both
   payload-flag orders must be **BLOCKED**; the plain POS-40/42 blocks must stay **BLOCKED**.
4. `saas_master` plan install must include `zgil_reporting` in the resulting module set.
5. Retail E2E must still print `R1_E2E_ALL_PASSED`.

---

## 8. Round 2 re-review — commit `16a2d09`

**Reviewed revision:** `16a2d09` ("feat(sprint8): implement R2 POS/Stock/Reporting and resolve Sprint 8
review blockers"). Sprint 8 is now committed; only `ZGIL_ERP_IMPLEMENTATION_PLAN.md` is dirty.

> **Verdict: REJECT — 1 blocker / 2 majors / 1 minor / 0 nits.**

All five round-1 findings are **closed** and the suite grew from 63 to 65 tests with no failures.
The discount cap, the payload-flag strip, the record rules and the plan packaging are real fixes,
not cosmetic ones. What keeps this round open is that the fix covered **one** of the two override
controls in `pos_controls.js`: a cashier can still cut a line price to 1 % of list with no PIN and
no `zgil.pos.audit.log` row, and the manager-approval path the server now demands is never wired
from the browser.

### 8.1 Checklist result

| # | Check | Result |
|---|---|---|
| 1 | Sprint 8 committed | **PASS** — `16a2d09` |
| 2 | Fresh DB `-i <48 plan modules> --test-tags /zgil_…,/review` | **PASS** — `0 failed, 0 error(s) of 65 tests` (`scratch/review-s8r2.log:2028`) |
| 3 | 50 % discount / payload-flag orders blocked | **PASS** — probes below |
| 4 | `zgil_reporting` reaches `installed` from the plan list | **PASS** — `ir_module_module`: `zgil_reporting | installed` after the 48-module plan install |
| 5 | Retail E2E still `R1_E2E_ALL_PASSED` | **NOT RUN** — the tenant provisioning harness (`odoo_template_finance`) still refuses connections; no E2E script exists in `scratch/` (only old logs) |

### 8.2 Round-1 findings — verification

| ID | Status | Evidence |
|---|---|---|
| **S8-B1** discount cap server-side | **CLOSED** | `pos18-discount-50pct: BLOCKED ValidationError: Discount 50.00% … exceeds the cashier limit of 10.00% … (POS-18)`; `pos18-discount-5pct: SUCCEEDED … audit_rows=0`; `pos18-discount-50-pin-ok: SUCCEEDED … audit_rows=1`; `pos18-discount-50-pin-bad: BLOCKED` (`scratch/probe_s8r2.py`) |
| **S8-B2** payload flag stripped | **CLOSED** | `pos40-no-stock-payload-flag: BLOCKED … (POS-40)`; `pos42-expired-lot-payload-flag: BLOCKED` (`scratch/probe_s8r2b.py`) |
| **S8-M1** `zgil_reporting` in a plan | **CLOSED** | `saas_master_bootstrap.xml:143` appends `zgil_reporting`; the 48-module plan list installs it to `installed` |
| **S8-m1** record rules on the new models | **CLOSED** | `security/zgil_pos_security.xml`, `security/zgil_reporting_security.xml`; cashier sees 0 rows of another company and `create` in another company raises `AccessError` (`rule-sync-log`, `rule-sync-log-create`) |
| **S8-m2** POS-42 end-to-end | **CLOSED** | `pos42-expired-lot-in-stock: BLOCKED ValidationError: Lot 'R2D-EXP' expired on … (POS-42)` with 10 units on hand (`scratch/probe_s8r2d.py`); `test_12` covers the sync path |

### 8.3 New findings this round

| ID | Severity | Area | Req | Finding | Evidence |
|---|---|---|---|---|---|
| **S8r2-B1** | **Blocker** | POS / Pricing | POS-71, POS-72, PRL-13 | **Price overrides are still enforced only in the browser.** `_check_zgil_discount_cap()` covers `discount` percentages only; nothing on the server constrains `price_unit`. A cashier syncing through `pos.order.sync_from_ui` books a ₦100 item at ₦1.00, state `paid`, with **no Manager PIN and no `zgil.pos.audit.log` row**. `pos_controls.js` demands a PIN for any unit-price change and logs `price_override`, so the server accepts what the UI refuses — the same class as round-1 S8-B1, and the plan explicitly requires logging "price/discount overrides" (`ZGIL_ERP_IMPLEMENTATION_PLAN.md:40`). | `pos_order.py:128-146` (discount only); `pos_controls.js:102-124`; `PROBE pos71-price-override-50: SUCCEEDED … unit=50.00 audit_rows=0` and `PROBE pos71-price-override-1: SUCCEEDED … unit=1.00 disc=0.00 total=1.00 audit_rows=0` (`scratch/probe_s8r2.py`) |
| **S8r2-M1** | Major | POS / Stock | POS-40 | **Lot quantities are double counted, so legitimate multi-lot sales are refused.** `_check_zgil_online_stock_and_lots()` appends one payload entry per `pack_lot_ids` line, each carrying the *whole* line `qty`. A single line of qty 2 covered by two lots against 2 units on hand is summed as “requested 4.00” and blocked. | `pos_order.py:24-38`; `PROBE lot-stock: available=2.00` then `PROBE pos40-two-lots-stock-ok: BLOCKED ValidationError: Insufficient stock for 'R2B Lot Item': available 2.00, requested 4.00 (POS-40)` (`scratch/probe_s8r2b.py`) |
| **S8r2-M2** | Major | POS / Pricing | POS-18, POS-71 | **The manager-approval path the server now requires is never wired from the client.** No JS writes `zgil_discount_approver_pin` (only `test_11` does), so the only accepted approvals are the payload PIN and the audit-log fallback. That fallback compares the *server-generated* `pos_reference`/`name` with the reference the client logged when the discount was set, and the client cannot know the server reference before sync: reproducing the UI sequence (audit row with the client order ref, then sync) still raises POS-18. Net effect: a cashier who gets a manager PIN in the POS cannot complete a discount above the cap. | `grep zgil_discount_approver_pin` → only `pos_order.py:65,84` and `tests/test_zgil_pos_ext.py:414`; `pos_controls.js:10-30` logs `pos_reference: order?.pos_reference \|\| order?.name`; `pos_order.py:160-172`; `PROBE ui-audit-row: created … ref='Order 00042-001-0007' approver=R2C Manager Emp` → `PROBE ui-flow-discount-50-after-approval: BLOCKED ValidationError: … (POS-18)` (`scratch/probe_s8r2c.py`) |
| **S8r2-m1** | Minor | Packaging | POS-18 | The cap is **off by default**: `zgil_max_cashier_discount_pct` defaults to `100.0`, i.e. "no cap", and no `pos.config` data record or plan provisioning step sets it. A freshly provisioned tenant has no discount cap until an administrator sets one. | `pos_config.py:29-34`; `grep zgil_max_cashier_discount_pct` shows only the field, the JS read, the view, the settings field and `test_11` |

### 8.4 What held up this round

* **Suite 65/65 green** (63 previously + `test_11` discount cap and `test_12` payload strip), no
  Sprint 1–7 regression.
* **Discount cap is genuinely server-side** for the PIN path: wrong PIN blocked, right PIN accepted
  and audited once.
* **Payload-flag strip works** at the RPC boundary for POS-40 and POS-42, on both the top-level and
  nested-key shapes; the old context route stays closed.
* **Record rules work** on `zgil.pos.sync.log` (and by the same pattern on the other four models):
  cross-company reads return nothing, cross-company `create` raises `AccessError`.
* **`zgil_reporting` installs from the plan list** and the tenant image already copies it.
* **POS-42 expiry now fires on its own merits** with stock on hand (round-1 S8-m2).

### 8.5 Still unverified

* **POS browser behaviour** — still no live preview and no headless Puppeteer run, so the PIN popup,
  the price-override prompt and the `pay()` guard remain read-only review (this is what hides
  S8r2-M2's production impact).
* **POS-34 approval staleness** — the harness could not produce a non-zero `cash_register_difference`
  in `odoo shell` (balance stayed 0 after a cash sale), so an approval granted before a recount is
  neither confirmed nor refuted. `scratch/probe_s8r2e.py` is inconclusive by construction.
* **Retail E2E / tenant provisioning** — unchanged blocker: `odoo_template_finance` rejects direct
  connections.
* **Warehouse Pro Tier** and the **Release 2 gate** — still not implemented/run.

### 8.6 Fix tickets (round 3)

1. **[S8r2-B1]** Enforce price overrides on the server the way the discount cap is enforced: compare
   `price_unit` to the product's list price (or a per-config floor) in `pos.order.line` `create`/
   `write`, require a manager approval for a decrease beyond the allowed tolerance, and write the
   `price_override` audit row from that path.
2. **[S8r2-M1]** Count lot-tracked quantities once per line (the pack-lot records carry no `qty`),
   not once per lot, and add a regression test with qty 2 across two lots against 2 units on hand.
3. **[S8r2-M2]** Carry the approved PIN (or an approval token) into the sync payload from
   `pos_controls.js`, or record the override against the order `uuid` and resolve the audit row by
   `uuid` in `_check_zgil_discount_cap`. Add a test that replays the UI sequence — audit row first,
   sync second — and expects `paid`.
4. **[S8r2-m1]** Decide the shipped default cap (data record or provisioning step) and prove a
   provisioned tenant starts with the control active.
