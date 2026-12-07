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
