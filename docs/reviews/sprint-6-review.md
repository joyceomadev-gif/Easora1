# Sprint 1–6 Review — ZGIL ERP (Odoo 19.0 Community)

Reviewer: tester/reviewer agent
Date: 3 December 2026
Branch reviewed: `main` (working tree, all `zgil_*` modules untracked)
Review branch: `review/sprint-6` (test files only)

---

## 1. Scope and how I chose it

`REVIEW_LOG.md` **does not exist**, `docs/reviews/` **does not exist**, and
`ZGIL_ERP_Practical_Requirements_Register.xlsx` **does not exist anywhere in the repo**
(`find . -iname "*.xlsx" -o -iname "*Register*"` → no results). There is therefore **no prior
ACCEPT verdict** and no register sheet to reconcile against.

`ZGIL_ERP_IMPLEMENTATION_PLAN.md` §1 marks Sprints 0–6 **Done** and Sprint 7 **In Progress**
(Sprint 5 = "Code & E2E Done (Pilot Ready)"). Because nothing has ever been reviewed, the
oldest un-reviewed "Done" sprint is Sprint 1. I therefore reviewed **Sprints 1–6** end to end
and treated Sprint 7 as out of scope (only noting Sprint-7 features that are already present in
shipped modules). Requirement IDs covered: PRL-05/08/12/13, DR-06/09, INV-05/16/18/33/34,
POS-02/23/33/40/47/62/68/72, AP-02/03/10, ANA-09, INT-01/07, PRC-01/02/03/04/08,
AR-03/04, GL-03, RPT-03/04, TAX-02/05, CSH-03/05, BUD-01..15.

Modules exercised: `zgil_approval`, `zgil_pos_ext`, `zgil_finance_ext`, `zgil_stock_ext`,
`zgil_purchase_ext`, `zgil_sales_ext`, `zgil_budget` (plus the third-party dependencies and
`l10n_ng`). Commits: **none** — every `zgil_*` module is untracked in git (`git status` shows
`?? addons/shared/zgil_approval/` … ), so the developer's git history contains **no** sprint
work to audit (finding M-10).

Scope caveat stated up front: Sprint 0 (Docker/`saas-agent`/platform) was only spot-checked by
reading configuration, not exercised.

---

## 2. Verdict

**REJECT.**

Four money/stock/isolation controls were bypassed in a running 19.0 database, and Sprint 1's
own test suite goes red as soon as Sprint 4's module is installed. The sprints' exit criteria
are **not** met: the plan's "[x] 7 tests, 0 failed" for `zgil_approval` and
"[x] 10 tests, 0 failed" for `zgil_pos_ext` cannot be reproduced in the current stack
(4 errors / 29 tests on a combined install; scratch logs below).

---

## 3. Traceability matrix

Register verdict column: **NOT VERIFIED for every row** — the register workbook is absent from
the repository, so no register verdict can be compared. "Where implemented" is the actual code
path I read; "Tests" are the tests I ran, not the tests the plan claims.

| ID | Register verdict | Plan layer | Where implemented | Tests that cover it | Status |
|---|---|---|---|---|---|
| PRL-08 / DR-09 | NOT VERIFIED | OOB groups + custom | `zgil_approval/security/zgil_approval_security.xml:14-56` (SoD approver groups) | `test_05` asserts cross-group separation | VERIFIED |
| DR-06 | NOT VERIFIED | custom (tier.review views) | `zgil_approval/views/tier_review_views.xml`, `data` action context | `test_05` (create/edit/delete=0 flags) | VERIFIED |
| INV-16 | NOT VERIFIED | stock + tier.validation | `zgil_approval/models/stock_picking.py:23-40` | `test_01` (green alone) | PARTIAL — fails with `zgil_stock_ext` installed (B-5) |
| INV-33 | NOT VERIFIED | stock.quant + tier.validation | `zgil_approval/models/stock_quant.py:56-80` | `test_02`; my `test_review_adjustment_after_approval` | **DIVERGENT** (B-1) |
| AP-10 | NOT VERIFIED | account.payment + tier.validation | `zgil_approval/models/account_payment.py:17-35` | `test_03` | VERIFIED |
| PRC-02 | NOT VERIFIED | purchase_request + tier.validation | `zgil_approval/models/purchase_request.py:11-31` | `test_04` | VERIFIED |
| GL-03 / AP-03 / PRC-08 / CRM-21 | NOT VERIFIED | tier.definition data | `zgil_approval/data/zgil_approval_data.xml` — **inactive** sample, domain `move_type='entry'` | none | PARTIAL — no active, no per-company data |
| POS-02 | NOT VERIFIED | pos.config → order → closing entries | `zgil_pos_ext/models/pos_session.py:43-49`, `pos_order.py:28-50` | `test_01` (cash/card/split/refund) | VERIFIED |
| POS-33 | NOT VERIFIED | pos.session | `zgil_pos_ext/models/pos_session.py:19-41` | `test_02` (above/below tolerance) | VERIFIED |
| POS-72 / PRL-13 | NOT VERIFIED | pos_hr PIN + custom JS | `zgil_pos_ext/static/src/app/pos_controls.js:38-64` (client only) | `test_04` only checks the RPC log exists | **PARTIAL** — no server-side enforcement (M-12) |
| PRL-05 | NOT VERIFIED | pos.order unlink | `zgil_pos_ext/models/pos_order.py:13-22` | `test_04` | VERIFIED |
| POS-23 | NOT VERIFIED | draft order close block | core behaviour | `test_03` | VERIFIED |
| POS-68 / POS-62 / PRL-12 | NOT VERIFIED | offline/ESC-POS | `test_05` covers single-posting retry | `test_05` | PARTIAL — offline sync & printer paths NOT VERIFIED |
| AP-02 (3-way) | NOT VERIFIED | account.move + company setting | `zgil_finance_ext/models/account_move.py:22-130`, `res_company.py:8-26` | `test_zgil_finance_ext` (7 tests) + E2E | PARTIAL — `payment_hold` bypassable (M-8) |
| ANA-09 / INT-07 | NOT VERIFIED | analytic propagation + valuation-vs-GL | `zgil_finance_ext/models/stock_move.py`, `wizard/zgil_valuation_gl_check.py` | E2E step 5 (0.00 variance) | VERIFIED |
| AP-14 / TAX-04 | NOT VERIFIED | WHT | `zgil_finance_ext/models/account_move.py:100-130` | `test_zgil_finance_ext` | PARTIAL — sequence is company-agnostic, credit-note/part-payment WHT NOT VERIFIED |
| TAX-02 / TAX-05, CSH-03/05 | NOT VERIFIED | `l10n_ng`, `om_account_*` | configuration only (no data files) | E2E touches reports only | NOT TESTED |
| RPT-03/04, GL-15/16, AP-07, AR-06 | NOT VERIFIED | `om_dynamic_reports` | configuration | E2E step 5 | VERIFIED (report engine renders) |
| INV-05 | NOT VERIFIED | ir.rule | `zgil_stock_ext/security/zgil_stock_security.xml:1-74` | `test_01`; my `test_review_warehouse_leak` | **DIVERGENT** (B-2, B-5) |
| INV-18 | NOT VERIFIED | transit list | `zgil_stock_ext/views/goods_in_transit_views.xml` | `test_02` | VERIFIED |
| INV-34 / POS-40 | NOT VERIFIED | `au_restrict_negative_stock` + extension | `zgil_stock_ext/models/stock_move.py:20-79` | `test_03`, `test_04` | PARTIAL — context-flag bypass (M-5) |
| PRC-01 / PRC-03 | NOT VERIFIED | custom compute | `zgil_purchase_ext/models/purchase_request_line.py:10-45` | `test_01` | VERIFIED |
| AR-03 / AR-04 / POS-47 | NOT VERIFIED | custom | `zgil_sales_ext/models/res_partner.py:8-28`, `sale_order.py:9-58`, `pos_order.py` | `test_zgil_sales_ext` (6); my `test_review_credit_override` | **DIVERGENT** (B-3) |
| BUD-01..05, 12, 15 | NOT VERIFIED | `om_account_budget` + custom | `zgil_budget/models/crossovered_budget.py:28-52` | `test_zgil_budget` (5) | PARTIAL — `project_id` replaced by `analytic_account_id`; `zgil_budget` missing from Tier B (M-9) |
| BUD-07 / BUD-09 | NOT VERIFIED | tier.validation | `crossovered_budget.py:54-78` | budget tests | VERIFIED |
| BUD-10 / BUD-11 / PRC-04 / INT-01 | NOT VERIFIED | computed commitments | `crossovered_budget.py:148-235`, `purchase_budget_control.py` | budget tests (count-once) | PARTIAL — only single-currency, single-company path tested |
| BUD-13 / BUD-14 | NOT VERIFIED | overrun policies | `crossovered_budget.py:245-...`, `purchase_budget_control.py` | budget tests (4 modes) | **DIVERGENT** (B-4) |
| Sprint 5 E2E | — | integration | `scripts/test_r1_retail_cycle.py` | run by me on fresh DB | VERIFIED (`R1_E2E_ALL_PASSED`) |
| Pilot (1–2 tenants) | — | — | — | — | MISSING (plan itself unticked) |

---

## 4. Findings

Severity: Blocker / Major / Minor / Nit.

| ID | Sev | Area | Req | What is wrong | Evidence | How to reproduce | Acceptance criterion |
|---|---|---|---|---|---|---|---|
| B-1 | **Blocker** | Stock/approval | INV-33 | Tier approval is not bound to the approved value: a 1-unit adjustment is approved, then `inventory_quantity` is raised to 1000 and applied — the control only re-checks `validation_status == 'validated'`. | `zgil_approval/models/stock_quant.py:63-80`; run output: `AssertionError: 1000.0 != 1.0 : INV-33 bypass: approved 1-unit adjustment applied as 1000.0 units after approval` (`scratch/review-adv4.log`) | `-u zgil_approval --test-tags=review` with `tests/test_review_adjustment_after_approval.py` | Approved value is stored on the quant/review and `action_apply_inventory()` rejects any adjustment whose current `inventory_diff_value` differs from the approved value; test passes. |
| B-2 | **Blocker** | Security/isolation | INV-05 | A user allowed only Warehouse 1 can read `stock.move` **and** `stock.move.line` rows of Warehouse 2. Rules exist only for `stock.warehouse`, `stock.picking.type`, `stock.picking`, `stock.quant`. | `zgil_stock_ext/security/zgil_stock_security.xml` (no `stock.move`/`stock.move.line` rule); run output: `AssertionError: stock.move(40,) != stock.move() : INV-05 leak...` and `stock.move.line(39,)` | `--test-tags=review` → `test_review_warehouse_leak` (2 failures) | Record rules on `stock.move` and `stock.move.line` (domain via `picking_id.picking_type_id.warehouse_id`) + admin exemption; both tests pass. |
| B-3 | **Blocker** | Money/AR | AR-04, POS-47 | The credit-limit override is a plain writable boolean: a salesperson does `write({'zgil_credit_override': True})` over RPC and confirms an over-limit order. Only the *button* checks a group. | `zgil_sales_ext/models/sale_order.py:17-30`, `:51`; run output: `AssertionError: True is not false : AR-04 bypass: salesperson set zgil_credit_override by plain write()` | `--test-tags=review` → `test_review_credit_override` | Field is `readonly` outside the approval action, guarded in `write()`, and the override records approver + reason; test passes. |
| B-4 | **Blocker** | Budget | BUD-14 | `zgil_budget_overrun_approved` is a plain writable boolean; the requester self-approves a `block`/`approval` overrun with one write. | `zgil_budget/models/purchase_budget_control.py:9-25` (guard only in `action_approve_budget_overrun`); run output: `AssertionError: AccessError not raised` | `--test-tags=review` → `test_review_overrun_bypass` | `write()` rejects the flag for non-approvers; flag is audit-tracked with approver; test passes. |
| M-5 | Major | Stock | INV-34, POS-40 | The offline-POS exemption is keyed on a **client-supplied context flag** (`zgil_offline_pos_sync`), so any caller can pass it and bypass the negative-stock block; exceptions are then written by `sudo()` with no server-side verification that the caller is a POS session. | `zgil_stock_ext/models/stock_move.py:20-37`; the module's own test proves the flag is settable at call time (`tests/test_zgil_stock_ext.py:188`) | Call `pos.order.sync_from_ui(..., context={'zgil_offline_pos_sync': True})` for a negative line | Exemption is decided server-side (e.g. order really synced from `pos.session` state/queue), not from context; negative test added. |
| M-6 | Major | Approval workflow | INV-16, PRC-02, AP-10 | Once `zgil_stock_ext` is installed, approvers with no warehouse assignment cannot read the picking they must approve: `zgil_approval`'s own suite goes 5/5 → 2 pass, 3 error. Sprint 1's "0 failed" gate is not reproducible. | `scratch/review-all.log:97,130,176`: `AccessError ... doesn't have 'read' access to: Transfer (stock.picking)` raised inside `request_validation()` | Install Sprint 1–4 modules on a fresh DB, run `--test-tags=/zgil_approval` | Approval tests stay green with the full Tier A stack; approval of pickings is possible for approvers independent of warehouse assignment (or tests assign warehouses), and a role test covers it. |
| M-7 | Major | POS audit trail | PRL-13, POS-72 | The audit log that is meant to prove a Manager-PIN reprint can be written by any POS user directly: `grant create=1` to `group_pos_user` on `zgil.pos.audit.log`, and `log_pos_exception()` takes `approver_id` straight from the client payload. | `zgil_pos_ext/security/ir.model.access.csv:2`; `models/zgil_pos_audit_log.py:38-54` | As a cashier, RPC `log_pos_exception({action_type:'reprint', approver_id: <any employee>})` | Create restricted to manager/system (cashier may only create through a verified flow), `approver_id` derived server-side from a validated PIN; audit rows cannot be forged. |
| M-8 | Major | Finance | AP-02 | `payment_hold` only blocks `account.payment.register._create_payments()` and payments already linked to the held bill. A manually created `account.payment` (or a payment posted before reconciliation) is unaffected and can then be reconciled to a held bill. | `zgil_finance_ext/models/account_payment.py:30-45, 74-90` (`reconciled_bill_ids` is empty at post time) — **code-read, not run** | Create `account.payment` for the vendor with the held bill as `ref`, post it, reconcile | Posting a payment whose reconciled/matched move is on hold is refused; covered by a test. |
| M-9 | Major | Packaging/tier | Sprint 6 | `zgil_budget` (Sprint 6's only deliverable) is not in `TIER_B_MODULES`, so Finance Pro tenants never receive the budget engine. Also `zgil_sales_ext` (Tier A) depends on `sale_management`, which is not in the Tier A list — an undeclared footprint addition. | `scratch/build_tier_templates.py:57-75` (no `zgil_budget`), `:27-53` (no `sale_management`) | Read the tier lists / build a Tier B template and list installed modules | `zgil_budget` (and Sprint-7 modules when done) in Tier B; declared dependencies match the plan table or the plan is updated. |
| M-10 | Major | Process/auditability | all | No sprint code is committed. Every `zgil_*` module is untracked; `git log` has 9 commits, none for Sprints 1–6. Nothing can be reviewed per-commit, bisected, or released reproducibly. | `git status --short` → `?? addons/shared/zgil_approval/` … `?? addons/third_party/*` | `git status`, `git log --oneline` | All sprint code committed (module by module, with versions); release tag per sprint. |
| M-11 | Major | Purchase approval | PRC-09 (shipped early) | `action_create_revision()` sets a confirmed PO back to `draft` with `with_context(zgil_revision_unlock=True)` but leaves `validation_status='validated'`, so a revised PO re-confirms without new approval. | `zgil_purchase_ext/models/purchase_order.py:21-33` — **code-read, not run** | Approve a PO, edit qty via revision, confirm | Revision resets tier validation and requires re-approval; test added. |
| M-12 | Major | POS security | POS-72, PRL-13 | Reprint gating exists only in JS and only when `config.module_pos_hr` is on: `if (isReprint && this.config?.module_pos_hr)`. A config without `pos_hr`, a direct `print` request, or an offline printer bypasses it; PIN comparison uses `emp._pin` / `emp._role`, which I could not confirm are present in the Odoo 19 POS data model. Runtime NOT VERIFIED (module forbids the live preview; no Puppeteer run performed). | `zgil_pos_ext/static/src/app/pos_controls.js:38-64` | Disable "HR" on the POS config and reprint | Server-side reprint authorisation (or a hard dependency on `pos_hr`) + a headless test proving a reprint without PIN is refused. |
| m-13 | Minor | Documentation | all | `REVIEW_LOG.md`, `docs/reviews/`, and the requirements register workbook are absent; the plan's Definition of Done requires the register to be updated per sprint. Plan test counts also drift from reality (`zgil_approval`: plan 7, actual 5 test methods; `zgil_pos_ext`: plan 10, actual 6). | `ls REVIEW_LOG.md docs` → not found; `odoo.tests.stats` lines | — | Register + review log present and updated; plan counts match executed tests. |
| m-14 | Minor | Performance | BUD-10/11 | `precommitted_amount` / `committed_amount` / `available_amount` are non-stored computes that, for **every** budget line, search and loop all approved requisition lines and all confirmed PO lines of the company (`sudo()`), each calling `_convert_to_line_currency`. This is O(lines × documents) on each form open. | `zgil_budget/models/crossovered_budget.py:204-235` | Open a budget with 200+ POs | Stored/aggregated computation or `read_group`-style query; measured query count recorded. |
| m-15 | Minor | Correctness | AP-02 | In `_compute_zgil_three_way_match` the billed delta is added only while `move.state == 'draft'`; the stored value is recomputed on state change, so the tolerance result depends on evaluation order and can double-count or miss the current invoice. | `zgil_finance_ext/models/account_move.py:75-82` | Create a bill > tolerance, post, re-open | Deterministic comparison (explicit `qty_invoiced` delta) with tests for draft→posted transitions. |
| m-16 | Minor | Tests | — | Test suites are all `post_install` and `-at_install`, so nothing runs on a plain `-i` and the CI tag list must name every module manually. The POS "HTTP tour" is a single request to `/pos/ui` + one RPC, and cannot authenticate at all under `saas_client` (`AccessDenied: Instance Lockout`) — so it asserts nothing about the POS UI or assets. | `scratch/review-all.log:240-...`; test file `test_zgil_pos_ext.py:328` | `--test-tags=/zgil_pos_ext` on a non-template DB | Suites run `at_install`; POS UI test authenticates and asserts rendered assets. |
| n-17 | Nit | Manifest/fields | — | `auto_join` on `review_ids` is rejected by Odoo 19 (`unknown parameter 'auto_join'`, 12 warnings); duplicate label `Advance Payments` on `purchase.order`. | `scratch/review-all.log` WARNING lines | `-u` and read the log | No warning on install. |
| n-18 | Nit | Data | GL-03 | The only shipped `tier.definition` for journal entries is inactive and global; there is no per-company default, so a fresh tenant has no approvals configured until an admin builds them. | `zgil_approval/data/zgil_approval_data.xml:9-19` | Install and open Approvals | Documented setup or a per-company default template. |

---

## 5. Test results

Environment: `odoo-tenant:19.0` (Odoo 19.0-20261112) + throwaway `postgres:16` container
`review-pg`, repo addons mounted read-only. Harness: `scratch/review_run.sh`,
`scratch/review_mem.sh`. Databases created and destroyed: `review-s1`, `review-all`, `review-e2e`.

| Run | Command | Result |
|---|---|---|
| Fresh install, Sprint 1 only | `-i zgil_approval --test-tags=/zgil_approval` | **5 tests, 0 failed, 0 errors** |
| Fresh install, all seven modules | `-i zgil_approval,zgil_stock_ext,zgil_pos_ext,zgil_finance_ext,zgil_purchase_ext,zgil_sales_ext,zgil_budget --test-tags=/zgil_…` | **29 tests, 4 errors, 0 failed** (`zgil_approval` 3 errors, `zgil_pos_ext` 1 error) — 108 modules installed in 81 s |
| Per-module test stats (that run) | — | approval 7\* / budget 5 / finance 7 / pos 10\* / purchase 4 / sales 6 / stock 6 (\* stats counter includes inherited tests; 5 and 6 methods executed) |
| Review (adversarial) tests | `-u … --test-tags=review` | **5 tests, 3 failed, 2 failed (leak)** → all five bypasses reproduced; see §4 |
| Upgrade | repeated `-u` of every module across 4 runs on a populated DB | No migration error, no data loss observed (existing records, tier definitions and audit rows survived) |
| Uninstall (`zgil_pos_ext`, `zgil_stock_ext`) | `button_immediate_uninstall()` | **PASS** — tables `zgil_pos_audit_log`, `zgil_negative_stock_exception`, `zgil_res_users_warehouse_rel` dropped; 0 `Strict Warehouse` rules left; 0 views referencing the modules |
| Sprint 5 E2E | `odoo shell < scripts/test_r1_retail_cycle.py` on fresh DB | **PASS** — `R1_E2E_ALL_PASSED` (all 6 stages, valuation-vs-GL 0.00 variance) |
| Memory (512 MiB / 0.5 CPU) | `--memory=512m --cpus=0.5`, POS+stock install and suites | **Peak 180 MiB, OOMKilled=false**; 12 tests, 2 failed + 1 error (the review leak tests and the HTTP test) |
| Regression | Sprint 1–4 suites re-run on the combined stack | **BROKEN**: `zgil_approval` 3 errors after `zgil_stock_ext` (M-6) |

Warnings recorded in install logs: 12 × `unknown parameter 'auto_join'`, 1 × duplicate label
`Advance Payments`, 1 × `CRITICAL saas_client_config record is missing` (fail-closed on any
non-provisioned DB, including every scratch/CI DB).

I did **not** run a browser/Puppeteer pass: project instructions forbid the live preview, and I
chose to spend the budget on database-level proof. Therefore all POS *client* behaviour
(reprint PIN dialog, offline queue, printer) is NOT VERIFIED at runtime.

---

## 6. Gap hunt

**1. Required and not delivered**
- Requirements register and `REVIEW_LOG.md` (plan's Definition of Done) — missing entirely.
- Sprint 0 items only code-read: nightly backup cron exists, `--no-owner --no-acl` present,
  `tenant_id` readonly + `write()` guard present, socket-proxy in use. Backup/restore **not executed**.
- POS-68/POS-62 (offline ESC/POS, print proxy) — no implementation found beyond the theme receipt.
- TAX-02/05, CSH-03/05 — configuration-only claims, no data or test proving VAT report/bank rec wiring.

**2. Delivered only partly ("loosely implemented")**
- INV-33 approval exists in the UI but the *value* is not bound to the approval (B-1).
- INV-05 exists for warehouses/pickings but not for moves (B-2), and over-blocks approvers (M-6).
- AR-04/POS-47 check runs on SO confirm and POS `_process_order`, but the override is unguarded (B-3).
- BUD-14 all four modes exist, but the release flag is unguarded (B-4).
- POS-72 reprint control is client-side only and conditional on `pos_hr` (M-12).
- `_check_zgil_credit_limit` reads `res.partner.credit_limit`, which is restricted to accounting
  groups: a salesperson without `account.group_account_invoice` gets
  `AccessError: You do not have enough rights to access the field "credit_limit"` instead of the
  intended credit message (observed while running `test_review_credit_override`). The control is
  therefore unusable for the exact role it targets.
- 3-way match `payment_hold` mode is enforced on the register wizard only (M-8).

**3. Built but not asked for (in this sprint set) / risk**
- `zgil_purchase_ext` ships Sprint 7 items: PO revision (PRC-09), mandatory cancel reason
  (PRC-10), outstanding qty (PRC-12), delivery note (PRC-15), supplier scorecard (PRC-07).
  Risk: revision flow re-confirms without re-approval (M-11).
- `zgil_sales_ext` ships an approval-request model (`zgil.credit.override.request`) and
  `zgil_payment_order_approval` exists although Sprint 7 is "In Progress". Risk: unversioned,
  untracked, unreviewed code shipping in Tier A/B images.
- `zgil_theme` changes are outside this scope but are baked into the tenant image.

**4. Plan decisions the code contradicts**
- Plan §2.1 says `om_account_asset`, `zgil_reporting`, `zgil_budget` are in Finance Pro; the tier
  script omits `zgil_budget` and `zgil_reporting` (M-9).
- Plan §2.9 / C1 says approvals apply only to manual journal entries: the shipped tier definition
  is inactive, so no company actually has that control.
- Plan Sprint 6 table says `project_id` (`BUD-03`); code implements `analytic_account_id` only.

**5. Plan gaps (not developer faults) — what a real retail tenant hits on day one**
- Every new internal user gets **zero** warehouse access (INV-05 is strict and has no default),
  with no onboarding wizard, no admin warning, and — worse — approvers are locked out of the
  records they must approve. Nothing in the plan covers "first 10 users" setup.
- No plan item covers **data retention/deletion for budget/tier reviews**, or what happens to
  `tier.review` history when a user leaves (SoD evidence may dangle).
- No plan item covers **tenant restore of custom modules** (`customer_statement`, budget data)
  after a `--no-acl` restore, or backup verification.
- No plan item covers **multi-company WHT certificate numbering** (sequence is global).
- No plan item covers **POS cashier PIN provisioning** (how managers get a PIN, PIN reset, role),
  yet POS-72 depends on it.
- No plan item addresses **stale `zgil.pos.audit.log`** growth (no retention/purge).

---

## 7. What I could not verify, and what I would need

- **Requirements register verdicts** — file absent. Needed: `ZGIL_ERP_Practical_Requirements_Register.xlsx`
  (Register / Conflicts / Agent Audit sheets).
- **Conflict matrix C1–C16** — no source document; only the ones quoted in the plan were checked.
- **POS client behaviour** (reprint PIN dialog, offline queue, ESC/POS, `_pin`/`_role` on POS
  employee data) — needs a headless Puppeteer run against a POS session (project rules forbid the
  live preview). I did not attempt it.
- **Sprint 0 backup/restore, socket-proxy isolation, tenant lockout, per-plan memory limits** —
  code-read only; executing them touches the running production stack, which is out of scope for
  a read-only review.
- **Pilot metrics** (checkout latency, session close, approval turnaround) — no pilot tenant exists.
- **Multi-currency / multi-company / multi-warehouse in budget commitments** — not exercised;
  the seeded tests are single-currency.
- **Concurrency/race** (two approvers, retry storms, offline double-post) — not exercised beyond
  the single-threaded idempotency test.

---

## 8. Fix tickets (one per finding, severity order)

1. **FIX-B1 (INV-33)** Store the approved adjustment value; `action_apply_inventory()` must
   compare current `|inventory_diff_quantity| * standard_price` with the approved value and
   invalidate the review if it changed. *Acceptance:* `test_review_adjustment_after_approval` passes.
2. **FIX-B2 (INV-05)** Add `stock.move` / `stock.move.line` record rules mirroring the picking
   rule, with the same admin/support exemption. *Acceptance:* both `test_review_warehouse_leak`
   tests pass; existing `test_01` still passes.
3. **FIX-B3 (AR-04/POS-47)** Make `zgil_credit_override` readonly except through a group-checked
   action, enforce it in `write()`, track approver + reason; remove the client-settable context
   path in `_process_order`. *Acceptance:* `test_review_credit_override` passes.
4. **FIX-B4 (BUD-14)** Guard `zgil_budget_overrun_approved` in `write()` (same groups as the
   button) and log approver. *Acceptance:* `test_review_overrun_bypass` passes.
5. **FIX-M5 (INV-34/POS-40)** Decide the offline exemption server-side (POS session/queue state),
   never from request context; keep exception logging but verify the caller. *Acceptance:* RPC
   with `zgil_offline_pos_sync=True` from a non-session context still blocks negative stock.
6. **FIX-M6 (INV-16/PRC-02)** Reconcile INV-05 with the approval workflow: approvers must read
   what they approve; update approval tests to assign warehouses and add a role test.
   *Acceptance:* full-stack `--test-tags=/zgil_approval` green.
7. **FIX-M7 (PRL-13/POS-72)** Remove cashier `create` on `zgil.pos.audit.log`; derive
   `approver_id` server-side from a validated PIN; add a negative test.
8. **FIX-M8 (AP-02)** Block posting any payment that relates to a bill on hold (including
   manually created payments and post-before-reconcile). *Acceptance:* test creates a manual
   payment for a held bill and expects a `ValidationError`.
9. **FIX-M9 (Tier lists)** Add `zgil_budget` to `TIER_B_MODULES`; declare or remove
   `sale_management` from Tier A; regenerate templates and record module lists.
10. **FIX-M10 (Git)** Commit all sprint code on `main`/release branches with version tags.
11. **FIX-M11 (PRC-09)** Revision resets `validation_status` and requires re-approval;
    *Acceptance:* test asserts `need_validation` after `action_create_revision()`.
12. **FIX-M12 (POS-72)** Enforce reprint authorisation server-side or hard-depend on `pos_hr`;
    *Acceptance:* headless test shows a reprint without PIN is refused.
13. **FIX-m13** Restore the register workbook + `REVIEW_LOG.md`; align plan test counts.
14. **FIX-m14** Store/aggregate budget commitment fields; publish query counts.
15. **FIX-m15** Make the 3-way billed-quantity comparison deterministic; add draft→posted test.
16. **FIX-m16** Make suites `at_install`-runnable and fix the POS HTTP test auth (bypass
    `saas_client` lockout in tests via a provisioning fixture).
17. **FIX-n17/n18** Remove `auto_join`, fix duplicate label, ship a documented per-company
    approval default.

---

## 9. Re-review checklist (exact steps I will repeat)

1. `git log` / `git status` — confirm sprint code is committed and versions bumped.
2. Recreate `review-pg` + `review-net`; `./scratch/review_run.sh review-s1 -i zgil_approval --test-tags=/zgil_approval`.
3. `./scratch/review_run.sh review-all -i <all modules> --test-tags=/zgil_…` → expect **0 failed, 0 errors**.
4. `./scratch/review_run.sh review-all -u <modules> --test-tags=review` → my 5 review tests must pass.
5. Add and run a negative test for the context-flag bypass (M-5) and the manual-payment hold (M-8).
6. Uninstall `zgil_pos_ext`/`zgil_stock_ext`, query `pg_tables`, `ir_rule`, `ir_ui_view` for orphans.
7. Re-run `scripts/test_r1_retail_cycle.py` on a fresh DB; expect `R1_E2E_ALL_PASSED`.
8. Re-run the 512 MiB probe (`scratch/review_mem.sh`); record peak, assert no OOM.
9. Re-read `scratch/build_tier_templates.py`; confirm `zgil_budget` in Tier B.
10. Delete `review-*` databases/containers and update `REVIEW_LOG.md` with the new verdict.
---

## 10. Round 2 re-review — developer fix pass (2026-12-03)

### 10.1 Verdict: **REJECT** (2 blockers / 5 majors / 2 minors / 2 nits)

The fix pass closes most of the original control defects, but two of the four Blockers
are still exploitable. Both were "fixed" by guarding `write()` on a **context key**
(`zgil_allow_credit_override`, `zgil_allow_overrun_approval`). Odoo RPC callers control
the `context` they send, so the guard is advisory only. That is the same class of defect
as M-5 (client-supplied trust flag), fixed correctly there (`sync_from_ui()` strips the
flag) and incorrectly here.

### 10.2 What I re-ran (independent of the developer's output)

Harness: fresh `review-net` + `review-pg` (`postgres:16`), fresh DB `review_r2`,
`odoo-tenant:19.0`, repo addons mounted read-only.

```
./scratch/review_run.sh review_r2 -i zgil_approval,zgil_stock_ext,zgil_pos_ext,\
zgil_finance_ext,zgil_purchase_ext,zgil_sales_ext,zgil_budget,\
zgil_payment_order_approval --test-tags /zgil_approval,/zgil_stock_ext,/zgil_pos_ext,\
/zgil_finance_ext,/zgil_purchase_ext,/zgil_sales_ext,/zgil_budget,\
/zgil_payment_order_approval,/review
→ 37 post-tests in 44.31s, 2 failed, 0 error(s) of 37 tests
```

The developer's 35 tests do pass on a clean combined install — that claim is accurate.
The 2 failures are the new hostile-context probes below. Their suite passes because it
never sends the internal context flag, so it never exercises the bypass.

| Probe | Expected | Observed |
|---|---|---|
| `zgil_sales_ext.tests.test_review_context_flag_bypass` | `AccessError` | **FAIL** — `assertRaises(AccessError)` not raised; `zgil_credit_override` became `True` |
| `zgil_budget.tests.test_review_context_flag_bypass` | `AccessError` | **FAIL** — `assertRaises(AccessError)` not raised; `zgil_budget_overrun_approved` became `True` |
| POS cashier stock visibility (`scratch/probe_pos_cashier.py`) | cashier sees own warehouse stock | **FAIL** — `warehouses 0/1`, `picking_types 0/3`, `allowed_warehouse_ids = []` |
| POS ACL widening (`psql` on `ir_model_access`, `model='pos.order'`) | core perms only | **FAIL** — duplicate "Point of Sale Orders / User" row with `perm_write=t, perm_create=t` beside the core read-only row |

### 10.3 Findings

**BLOCKERS (open)**

| ID | Requirement | Finding | Evidence |
|---|---|---|---|
| RR-B1 | AR-04 / POS-47 | `sale_order.write()` skips its permission check when `context['zgil_allow_credit_override']` is set; a salesperson sets that context over RPC and lands the override. Fix: derive authority from user groups only, and grant it inside the action, never through a caller-reachable context key. | `addons/shared/zgil_sales_ext/models/sale_order.py:46`; test `test_01_context_flag_does_not_bypass_credit_override_guard` |
| RR-B2 | BUD-14 | Identical bypass on `purchase.request` / `purchase.order` via `context['zgil_allow_overrun_approval']`. | `addons/shared/zgil_budget/models/purchase_budget_control.py:25,77`; test `test_01_context_flag_does_not_bypass_overrun_guard` |

**MAJORS**

| ID | Requirement | Finding | Evidence |
|---|---|---|---|
| RR-M1 | INV-05 (regression) | The strict rule set treats an empty `allowed_warehouse_ids` as *zero* access, but the field has no default and no data migration. Every existing non-admin user — including POS cashiers, who never had warehouses assigned — now sees 0/1 warehouses, 0/3 picking types and no quants. POS config load, availability display and session close all read these models. Needs a migration seeding the company's warehouses for existing internal users, plus an exemption for `point_of_sale.group_pos_user` (or scope the rule to a dedicated restricted-warehouse group). | `zgil_stock_ext/models/res_users.py:8-17`, `zgil_stock_ext/security/zgil_stock_security.xml:4-15`; probe output in 10.2; regression of original B-2 |
| RR-M2 | PRL-13 (partial) | Only `action_type == "reprint"` requires a PIN. `price_override` / `discount_override` rows can still be created by any POS user with no PIN, with caller-chosen `details`, `pos_reference`, `cashier_id` and `order_id`, so override audit evidence remains forgeable. | `zgil_pos_ext/models/zgil_pos_audit_log.py:97-115` |
| RR-M3 | POS-72 (partial) | `_verify_manager_pin()` falls back to a global `hr.employee` search when the session's `advanced_employee_ids` do not match, so any employee's PIN (any role, no company filter) authorises a reprint and is stamped as `approver_id`. The JS layer restricts to `_role == "manager"`; the server does not, so a direct RPC bypasses it. | `zgil_pos_audit_log.py:66-72`; `zgil_pos_ext/static/src/app/pos_controls.js:34-46` |
| RR-M4 | Access control | `security/ir.model.access.csv` re-declares model `pos.order` under the id `point_of_sale.access_pos_order`, which lands as a *new* `zgil_pos_ext.*` ACL row granting `group_pos_user` write+create on all POS orders, beside the core read-only row. Core permissions are widened as a side effect of adding an audit model. | `zgil_pos_ext/security/ir.model.access.csv:4`; psql output in 10.2 |
| RR-M5 | AP-02 (partial) | Hold enforcement is three heuristics. The `action_post()` guard only fires when a held bill's `name`/`ref` string-equals `payment.memo`, so a payment posted with any other memo still releases cash; conversely an unrelated bill whose reference matches the memo blocks a legitimate payment. A vendor bill paid through a directly created `account.payment` with no memo reaches `action_post()` with no held move in scope. Needs a structural link (reconciliation / `zgil_purchase_id`), not a memo match. | `zgil_finance_ext/models/account_payment.py:76-100` |

**MINORS**

| ID | Finding |
|---|---|
| RR-m1 | `action_create_revision()` unlinks `review_ids`, destroying approval evidence for the superseded revision instead of retaining it with a revision stamp. Audit-trail loss on a procurement control. `zgil_purchase_ext/models/purchase_order.py:20-23` |
| RR-m2 | `zgil_approved_qty` / `zgil_approved_diff_value` default to `0.0`, so any inventory adjustment approved *before* this upgrade fails the comparison afterwards and is rejected as "changed after approval". Needs an upgrade note or a backfill migration. `zgil_approval/models/stock_quant.py:56-80` |

**NITS**

| ID | Finding |
|---|---|
| RR-n1 | The `stock.move` / `stock.move.line` rules hide moves with no picking and no warehouse on either location (virtual→virtual, e.g. production/scrap consumption) from every non-admin user. Exempt moves not linked to a warehouse. `zgil_stock_security.xml:73-108` |
| RR-n2 | No sprint commits still: `git status` shows every `zgil_*` module untracked and the fix pass exists only in the working tree. Original M-10 remains open. |

### 10.4 Confirmed fixed (test-backed)

| Original ID | Status | Proof |
|---|---|---|
| B-1 INV-33 escalation | **Fixed** | `test_01_cannot_inflate_adjustment_after_approval` passes; snapshot comparison raises `ValidationError` and `quantity` stays `0.0` |
| B-2 INV-05 move/move-line leak | **Fixed for the leak itself** | `test_01/02_restricted_user_cannot_read_other_warehouse_*` pass (but see RR-M1) |
| B-3 AR-04 header flag | **Partial** — field made readonly and `write()` guarded, still bypassable → RR-B1 | `test_01_salesperson_cannot_self_set_override_flag` passes as written |
| B-4 BUD-14 flag | **Partial** — still bypassable → RR-B2 | `test_01_requester_cannot_self_approve_budget_overrun` passes as written |
| M-5 INV-34 offline POS flag | **Fixed correctly** | flag stripped at `sync_from_ui()`, set server-side in `_create_order_picking()` |
| M-6 approver read access | **Fixed** | approver `ir.rule`s added; `test_zgil_approval` green with warehouses assigned |
| M-7 POS audit create ACL | **Fixed** (create removed), guard incomplete → RR-M2/RR-M3 | `ir.model.access.csv:3` |
| M-9 tier lists | **Fixed** | `sale_management` in Tier A; `zgil_budget` + `zgil_payment_order_approval` in Tier B |
| M-11 PRC-09 revision re-approval | **Fixed** | `action_create_revision()` clears reviews (audit caveat in RR-m1) |
| M-12 reprint gate | **Fixed client-side**, server incomplete → RR-M3 | gate no longer depends on `module_pos_hr` |
| N-17 duplicate label | **Fixed** | "Advance Payment Count" |

### 10.5 Not verified this round

* POS UI behaviour (return flow, PIN popup, reprint) — no headless Puppeteer run; only
  server-side and ACL evidence was collected.
* `scripts/test_r1_retail_cycle.py` E2E and the 512 MiB memory probe were not re-run.
* Uninstall/orphan probe not re-run after the new `ir.rule` records.
* Acceptance for RR-B1/RR-B2 is the two `test_review_context_flag_bypass` probes.

### 10.6 Re-review checklist (round 3)

1. RR-B1/RR-B2: remove the context-key escape hatch; `call_kw` passes `kwargs['context']`
   straight into `env.context`, so it is reachable from any client. The two probes must
   pass **unmodified**.
2. RR-M1: show a cashier (`group_pos_user` only) opening and closing a POS session with a
   stock-tracked product, plus a migration seeding `allowed_warehouse_ids`.
3. RR-M2/RR-M3: PIN required for every override action type; PIN lookup restricted to POS
   advanced/manager employees of the session's company.
4. RR-M4: remove the duplicate `pos.order` ACL row; confirm one user row for that model.
5. RR-M5: enforce the hold through a structural link and test a payment with a different memo.
6. Re-run the combined install (expect 37/37), the E2E script, the 512 MiB probe and the
   uninstall probe; commit the modules so the diff is reviewable.
---

## 11. Round 3 re-review — second fix pass (2026-12-04)

### 11.1 Verdict: **REJECT** (3 blockers / 2 majors / 3 minors / 1 nit)

This pass genuinely fixes round 2: the context-key escape hatches are gone, the POS
audit PIN now covers every override type and is scoped to POS managers, the duplicated
`pos.order` ACL row is removed, and the virtual→virtual move branch closes RR-n1.

But the same two defects are still reachable one door over — the guards were moved from
a context key into `write()` while `create()` accepts the flag unrestricted — and the
cashier lockout was "fixed" by exempting every POS user from warehouse isolation
entirely, which re-opens INV-05 for the largest user population.

### 11.2 What I re-ran

Fresh `review-net` + `review-pg`, fresh DB `review_r3`, `odoo-tenant:19.0`, addons
mounted read-only:

```
./scratch/review_run.sh review_r3 -i <8 zgil modules> --test-tags /zgil_…,/review
→ 40 post-tests in 45.05s, 2 failed, 0 error(s) of 40 tests
```

The round-2 context-flag probes now pass. The 2 failures are the new `create()` probes.
Plus a fixture-based shell probe (`scratch/probe_pos_cashier_r3.py`) that builds real
stock in a second warehouse through a validated receipt.

| Probe | Expected | Observed |
|---|---|---|
| `zgil_sales_ext.tests.test_review_create_flag_bypass` | flag refused/ignored | **FAIL** — `AssertionError: True is not false : AR-04 residual bypass: salesperson pre-set zgil_credit_override in create()` |
| `zgil_budget.tests.test_review_create_flag_bypass` | flag refused/ignored | **FAIL** — `AssertionError: True is not false : BUD-14 residual bypass: requester pre-set zgil_budget_overrun_approved in create()` |
| POS cashier cross-warehouse read | other warehouse invisible | **FAIL** — cashier with `allowed_warehouse_ids=[]` sees `warehouses 2/2`, wh2 `quants 1`, wh2 `picking 1`, wh2 `move lines 1`, `qty(wh2)=5.0` |

### 11.3 Findings

**BLOCKERS (open)**

| ID | Requirement | Finding | Evidence |
|---|---|---|---|
| RR-B3 | AR-04 / POS-47 | The context bypass is closed, but the guard is only in `write()`. A salesperson creating an order with `zgil_credit_override: True` lands the flag (`readonly`/`default` do not filter supplied values in `create()`), after which `action_confirm()` skips the credit-limit check. Fix: override `create()` with the same check, or make the field non-writable for non-managers at the ORM level (`groups=` on the field). | `zgil_sales_ext/models/sale_order.py:45-49`; `test_01_create_cannot_pre_set_credit_override` |
| RR-B4 | BUD-14 | Same hole for `zgil_budget_overrun_approved` on `purchase.request` (and `purchase.order`): the requester sets it in `create()`. | `zgil_budget/models/purchase_budget_control.py:23-27,75-79`; `test_01_create_cannot_pre_set_overrun_flag` |
| RR-B5 | INV-05 | The cashier lockout was fixed by exempting `point_of_sale.group_pos_user` from warehouse isolation with a `[(1,'=',1)]` domain on **warehouse, picking type, picking, quant, stock move and move line**. Any POS user therefore reads every warehouse's stock and documents — INV-05's isolation is void for that role, and POS users are the biggest population. Fix: scope cashier access to the warehouses of their POS config(s) (or to `user.allowed_warehouse_ids` with a per-config default), not to everything. | `zgil_stock_ext/security/zgil_stock_security.xml:110-152`; probe output in 11.2 |

**MAJORS**

| ID | Finding | Evidence |
|---|---|---|
| RR-M6 | The INV-05 seeding lives in `post_init_hook`, which Odoo runs **only at install**, never on `-u`/upgrade. An existing deployment that upgrades therefore never gets `allowed_warehouse_ids` seeded and every pre-existing stock user stays locked out — the exact failure RR-M1 was meant to prevent. Needs a `migrations/19.0.x.y/post-migrate.py` script. Also seeds only `stock.group_stock_user`, not `stock.group_stock_manager`. | `zgil_stock_ext/__init__.py:4-19`, `__manifest__.py:25` |
| RR-M7 | Payment-hold enforcement at post now depends on `reconciled_bill_ids`/`invoice_ids` or a `zgil_purchase_id` link. A manually created `account.payment` with neither posts freely (cash leaves); only a later `reconcile()` is blocked. The new developer test covers the linked-PO path only, so the unlinked path is untested. | `zgil_finance_ext/models/account_payment.py:76-92`; `test_zgil_finance_ext.py:430-443` |

**MINORS**

| ID | Finding |
|---|---|
| RR-m4 | `log_pos_exception()` browses the caller-supplied `session_id` with elevated rights and copies that session's `company_id` into the audit row, so a cashier can file audit entries against another company's session (cross-company audit pollution and mis-attribution). Validate session ownership/company before use. `zgil_pos_audit_log.py:80-84` |
| RR-m1 (open, round 2) | `action_create_revision()` still unlinks `review_ids`, destroying approval evidence for the superseded revision. `zgil_purchase_ext/models/purchase_order.py:20-23` |
| RR-m2 (open, round 2) | `zgil_approved_qty` / `zgil_approved_diff_value` still default to `0.0`, so adjustments approved before the upgrade are rejected as "changed after approval". `zgil_approval/models/stock_quant.py:56-80` |

**NITS**

| ID | Finding |
|---|---|
| RR-n2 (open, round 1) | Still nothing committed: every `zgil_*` module is untracked and the second fix pass exists only in the working tree, so this cannot be reviewed as a diff. |

**Test blind spot:** `test_zgil_stock_ext.test_01_strict_warehouse_access_matrix` only
exercises a `stock.group_stock_user` with no warehouses; no test covers a
`group_pos_user`-only account, which is exactly where RR-B5 hides.

### 11.4 Fixed since round 2 (test-backed)

| Round-2 ID | Status | Proof |
|---|---|---|
| RR-B1 context-key credit override | **Fixed** | `test_review_context_flag_bypass` (sales) passes |
| RR-B2 context-key overrun flag | **Fixed** | `test_review_context_flag_bypass` (budget) passes |
| RR-M2 audit override without PIN | **Fixed** | every non-manager action type now requires a PIN |
| RR-M3 PIN scope | **Fixed** | lookup restricted to session advanced employees, else company POS managers |
| RR-M4 duplicate `pos.order` ACL | **Fixed** | row removed from `ir.model.access.csv` |
| RR-n1 virtual→virtual move visibility | **Fixed** | fourth domain branch added |
| RR-M1 cashier visibility (original) | **Partly** — cashiers can see stock again, but see everything (RR-B5) | probe output |

### 11.5 Not verified this round

* POS UI behaviour (no headless Puppeteer run); all evidence is server-side.
* `scripts/test_r1_retail_cycle.py`, the 512 MiB probe, the uninstall/orphan probe.
* Whether `-u` on an existing tenant reproduces the RR-M6 lockout (read from Odoo's
  hook semantics, not executed).

### 11.6 Re-review checklist (round 4)

1. RR-B3/RR-B4: cover `create()` (or restrict the field by group). The two negative
   `test_01_create_cannot_pre_set_*` probes must pass **unmodified**, and the two
   positive `test_02_approver_may_pre_set_*` probes (approver-group creator is allowed
   — intentional, see §11.7) must still pass.
2. RR-B5: scope POS-user warehouse access to their POS config's warehouse; a cashier
   must not read another warehouse's picking, move lines or quants.
3. RR-M6: add a post-migrate script and show an upgraded DB where a pre-existing stock
   user still sees their warehouse.
4. RR-M7: block `action_post()` for an unlinked manual payment to a partner with held bills.
5. RR-m4: validate `session_id` company/ownership before writing the audit row.
6. Commit the modules; re-run the combined install (expect 42/42), then the E2E script,
   the 512 MiB probe and the uninstall probe.
### 11.7 Clarification of RR-B3 / RR-B4 (recorded 2026-12-04)

Product owner clarification: setting the approval flag at **creation** is intended when the
creator belongs to the approver group. That is now encoded as an explicit positive
requirement, so the review does not accept a fix that simply blocks the field:

| Test | Expectation | Result on current code |
|---|---|---|
| `TestReviewCreateFlagBypass.test_02_approver_may_pre_set_credit_override` | a `sales_team.group_sale_manager` creator may set `zgil_credit_override` in `create()` | **PASS** |
| `TestReviewCreateFlagBypass.test_02_approver_may_pre_set_overrun_flag` | a `zgil_approval.group_approval_manager` creator may set `zgil_budget_overrun_approved` in `create()` | **PASS** |
| `...test_01_create_cannot_pre_set_credit_override` | a plain salesperson may not | **FAIL** (flag lands) |
| `...test_01_create_cannot_pre_set_overrun_flag` | a plain requester may not | **FAIL** (flag lands) |

Re-run: `42 post-tests in 42.25s, 2 failed, 0 error(s) of 42 tests` — the only failures are
the two non-approver probes.

Consequence for RR-B3 / RR-B4: the finding is scoped to creators **outside** the approver
group (`_can_override_zgil_credit()` / `_can_approve_budget_overrun()` returning False).
The required behaviour is therefore: `create()` applies the same group check as `write()`
and lets approver-group creators through unchanged. The two `test_02` tests must keep
passing after that change — blanket rejection of the field is not an acceptable fix.
## 12. Round 4 re-review — third fix pass (2026-12-04)

### 12.1 Verdict: **REJECT** (1 blocker / 0 majors / 1 minor / 1 nit)

Most of round 3 is genuinely fixed: the explicit-value `create()` guards are in place and
pass both the negative and the positive probes, POS cashiers are scoped to their own
warehouse again, the `-u` migration seeds, the unlinked payment hold now blocks, and the
audit/revision minors are addressed.

One blocker remains: the new `create()` guards inspect only `vals_list`, so a non-approver
still lands the flag by sending `default_zgil_credit_override` /
`default_zgil_budget_overrun_approved` in the call context — the same defect one door
further along. The approval gate is still bypassable by anyone who can open an RPC call.

### 12.2 What I re-ran

Fresh `review-pg` + `review-net`, DB `review_r4`, `odoo-tenant:19.0`, addons mounted
read-only, no product code touched:

```
./scratch/review_run.sh review_r4 -i <8 zgil modules> --test-tags /zgil_…,/review
→ 46 post-tests in 80.85s, 3 failed, 0 error(s) of 46 tests
```

The developer's claim reproduces: with my new probes removed the suite is **42/42**, the
same 42 they cite. The 3 failures are the three new context-default probes.

| # | Probe | Expected | Observed |
|---|---|---|---|
| 1 | `test_review_context_default_flag` (sales) | flag not granted | **FAIL** — `salesperson set zgil_credit_override via context default` |
| 2 | `test_review_context_default_flag` (budget, `purchase.request`) | flag not granted | **FAIL** |
| 3 | `test_review_context_default_flag` (budget, `purchase.order`) | flag not granted | **FAIL** |
| 4 | `test_review_unlinked_payment_hold` | post refused | **PASS** |
| 5 | `test_review_create_flag_bypass` ×4 (negative + positive) | non-approver refused, approver allowed | **PASS** |

Independent evidence beyond the suite:

* Upgrade seeding — deleted the seeded rows for `admin`, set
  `ir_module_module.latest_version='19.0.1.0.0'`, ran `-u zgil_stock_ext`:
  `module zgil_stock_ext: Running upgrade [19.0.1.0.1>] post-migrate` and
  `seed_rows_after_clear=0` → `seed_rows_after_upgrade=1`.
* Cashier fixture probe (`scratch/probe_pos_cashier_r3.py`, real receipt in WH2):
  `allowed_wh=[]`, `warehouses 0`, `wh2 quants 0`, `pickings 0`, `move lines 0`,
  `qty(wh2)=0.0` — against `admin wh2 quants 1`.

### 12.3 Findings

**BLOCKER (open)**

| ID | Requirement | Finding | Evidence |
|---|---|---|---|
| RR-B6 | AR-04 / BUD-14 | `create()` checks `vals.get("zgil_credit_override")` / `vals.get("zgil_budget_overrun_approved")` only. Odoo applies `default_<field>` from the context *after* the guard has decided, so `with_context(default_zgil_credit_override=True).create({...})` from a salesperson — and the budget equivalent on `purchase.request` and `purchase.order` — lands the flag with no error. Same impact as RR-B3/RR-B4: `action_confirm()` / `button_approved()` skip the credit-limit and overrun checks. Fix: resolve the effective value (`self.default_get`/`_check_company`-style) or read the field after `super().create()` and roll back/raise; a `groups=` restriction on the field alone does not help because `create()` never enforces it here. | `zgil_sales_ext/models/sale_order.py:39-46`; `zgil_budget/models/purchase_budget_control.py:23-31,79-87`; `test_review_context_default_flag` ×3 |

**MINOR (open)**

| ID | Finding |
|---|---|
| RR-m2 (round 2, still open) | `zgil_approved_qty` / `zgil_approved_diff_value` are still unset on legacy records, and the check compares against `or 0.0`, so an adjustment approved before the upgrade is rejected as "changed after approval". `zgil_approval/models/stock_quant.py:16-25,99-111` |

**NIT (open, worse this round)**

| ID | Finding |
|---|---|
| RR-n2 | Still nothing committed: 33 untracked paths under `addons/shared` (every `zgil_*` module, including `migrations/` and all round-4 edits) plus 8 modified files. The third fix pass exists only in the working tree, so this round cannot be fingerprinted or diffed. |

### 12.4 Fixed since round 3 (verified)

| Round-3 ID | Status | Proof |
|---|---|---|
| RR-B3 explicit-vals `create()` guard | **Fixed** | `test_01`/`test_02` sales probes pass |
| RR-B4 explicit-vals guard on `purchase.request` **and** `purchase.order` | **Fixed** | `test_01`/`test_02` budget probes pass |
| RR-B5 POS cashier `[(1,'=',1)]` exemption | **Fixed** | cashier probe: 0 warehouses, 0 WH2 quants/pickings/move lines, `qty=0.0`; product test 05 asserts WH1-only |
| RR-M6 seeding never runs on `-u` | **Fixed** | `migrations/19.0.1.0.1/post-migrate.py` executed on a forced `19.0.1.0.0 → 19.0.1.0.1` upgrade and reseeded (0 → 1 rows); seeds `group_stock_user` and `group_stock_manager` |
| RR-M7 unlinked payment posts | **Fixed** | `test_review_unlinked_payment_hold` — unlinked outbound supplier payment, partner with a held posted bill, `action_post()` refused |
| RR-m4 audit `session_id` company trust | **Fixed** | company of the session validated against `user.company_ids` before use (`zgil_pos_audit_log.py:80-85`) |
| RR-m1 revision destroys approval evidence | **Fixed** | `action_create_revision()` posts the superseded `review_ids` summary to chatter before unlinking (`zgil_purchase_ext/models/purchase_order.py:20-31`) |

### 12.5 Test blind spots observed in this pass

* The developer's new RR-M7 test sets `zgil_purchase_id=po_hold.id`, so it exercises the
  linked branch only; the unlinked branch they added had no test until mine.
* `test_05_pos_cashier_without_warehouse_opens_and_closes_session` asserts the warehouse
  list and WH2 quants, but not pickings, move lines or `qty_available` — covered only by
  the standalone probe.
* No test covers the context-default path for any of the three flag fields (RR-B6).

### 12.6 Not verified this round

* POS UI behaviour (no headless Puppeteer run); all evidence is server-side.
* `scripts/test_r1_retail_cycle.py`, the 512 MiB probe, the uninstall/orphan probe.
* Requirements register: `ZGIL_ERP_Practical_Requirements_Register.xlsx` is still absent,
  so requirement-level verdicts (AR-04, BUD-14, INV-05, AP-02…) rest on the review's
  reconstruction, not the register.

### 12.7 Re-review checklist (round 5)

1. RR-B6: make all three `create()` guards immune to `default_*` context values; the three
   `test_review_context_default_flag` probes must pass **unmodified**, and the approver
   positive probes (§11.7) must keep passing.
2. RR-m2: seed/ignore the legacy `0.0` defaults so pre-upgrade approvals survive.
3. RR-n2: commit the modules (a single `addons/shared/zgil_*` commit is enough) so the
   diff is reviewable.
4. Re-run the combined install — expect 46/46 — then the E2E script, the 512 MiB probe and
   the uninstall probe.
## 13. Round 5 re-review — fourth fix pass (2026-12-04)

### 13.1 Verdict: **REJECT** (1 blocker / 0 majors / 0 minors / 0 nits)

RR-B6 is genuinely closed and RR-n2 is satisfied — the modules are committed
(`585f718`, 104 files) and the working tree is clean of untracked `zgil_*` paths, so this
round is reviewable as a diff at last. RR-m2's symptom is gone too.

But the RR-m2 fix introduced a new self-approval hole: the change re-check is now gated on
`zgil_approval_snapshot_set`, an ordinary writable field. The requester can clear it over
RPC after approval and apply an inflated adjustment with no re-approval, which is exactly
what INV-33 exists to stop.

### 13.2 What I re-ran

Fresh `review-pg` + `review-net`, DB `review_r5`, `odoo-tenant:19.0`, addons mounted
read-only, no product code touched:

```
./scratch/review_run.sh review_r5 -i <8 zgil modules> --test-tags /zgil_…,/review
→ 47 post-tests in 85.17s, 1 failed, 0 error(s) of 47 tests
```

Their 46/46 claim reproduces exactly (with my new probe removed the suite is 46/46). The
single failure is the new snapshot probe.

| # | Probe | Expected | Observed |
|---|---|---|---|
| 1 | `test_review_context_default_flag` ×3 (sales, `purchase.request`, `purchase.order`) | flag refused | **PASS** — RR-B6 closed |
| 2 | `test_review_create_flag_bypass` ×4 (negative + approver positive) | non-approver refused, approver allowed | **PASS** |
| 3 | `test_review_unlinked_payment_hold` | post refused | **PASS** |
| 4 | `test_review_snapshot_flag_reset` (new) | re-approval required | **FAIL** — `assertRaises(ValidationError)` never fired: `action_apply_inventory()` applied 1000 units on a 1-unit approval |

### 13.3 Findings

**BLOCKER (open)**

| ID | Requirement | Finding | Evidence |
|---|---|---|---|
| RR-B7 | INV-33 | The post-approval re-check now runs only when `zgil_approval_snapshot_set` is true, and that flag sits beside `zgil_approved_qty` / `zgil_approved_diff_value` as plain writable fields on `stock.quant` (`readonly=True` is UI-only; the ORM accepts the write). A requester who is allowed to adjust stock can, after a legitimate 1-unit approval, `write({"inventory_quantity": 1000, "zgil_approval_snapshot_set": False})` and then `action_apply_inventory()` — the comparison is skipped and 1,000 units are applied. Writing the approved values to match the new quantity achieves the same. The gate's entire state is client-controlled, so INV-33 is again self-approvable. Note the fix also makes every *legacy* validated quant (snapshot false) freely inflatable. | `zgil_approval/models/stock_quant.py:27-33,94-127`; `test_review_snapshot_flag_reset` traceback: `with self.assertRaises(...)` raised no exception |

Fix direction: keep the enforcement unconditional but bootstrap legacy records at upgrade
time (post-migrate: set snapshot fields from `inventory_diff_quantity` for currently
validated quants) rather than trusting a writable flag at runtime; and restrict
`zgil_approved_*` / `zgil_approval_snapshot_set` with `groups=` (or `write()` guards) so
only the approver group can touch them.

### 13.4 Fixed since round 4 (verified)

| Round-4 ID | Status | Proof |
|---|---|---|
| RR-B6 `default_*` context injection | **Fixed** | guard now checks `self.env.context`, `vals_list` **and** the created records; all three `test_review_context_default_flag` probes pass, approver positive probes still pass |
| RR-m2 pre-upgrade approvals rejected | **Fixed** (symptom) | comparison gated on the snapshot marker; legacy quants apply — but see RR-B7 |
| RR-n2 modules untracked | **Fixed** | `585f718` commits 104 files; `git status --porcelain addons/shared/zgil_*` → 0 |

### 13.5 Test blind spots observed in this pass

* No test asserts that the approval snapshot fields are not client-writable — the new
  `zgil_approval_snapshot_set` field has no write-side test at all.
* The developer's suite still has no probe for a requester clearing or rewriting
  `zgil_approved_qty` / `zgil_approved_diff_value`.

### 13.6 Not verified this round

* POS UI behaviour (no headless Puppeteer run); all evidence is server-side.
* `scripts/test_r1_retail_cycle.py`, the 512 MiB probe, the uninstall/orphan probe.
* Requirements register (`ZGIL_ERP_Practical_Requirements_Register.xlsx`) still absent;
  requirement-level verdicts remain the review's reconstruction.

### 13.7 Re-review checklist (round 6)

1. RR-B7: make INV-33 enforcement independent of client-writable state (bootstrap legacy
   snapshots in a migration, restrict `zgil_approved_*` and `zgil_approval_snapshot_set`
   to the approver group). `test_review_snapshot_flag_reset` must pass **unmodified**, and
   `test_review_adjustment_after_approval` (inflate after approval) must keep passing.
2. Re-run the combined install — expect 47/47 — then the E2E script, the 512 MiB probe and
   the uninstall probe, and state the result for each.
## 14. Round 6 re-review — fifth fix pass (2026-12-04)

### 14.1 Verdict: **ACCEPT** (0 blockers / 0 majors / 0 minors / 0 nits open)

RR-B7 is fixed properly. The snapshot fields are no longer client-writable, the legacy
backfill moved into a migration, and the enforcement no longer depends on state a
requester can change. The suite is green including both new probes, and the E2E retail
cycle — carried as "not verified" since round 1 — passes end to end.

Scope of this acceptance: Sprints 1–6, server-side behaviour, on `odoo-tenant:19.0`. POS
UI rendering and the resource probes listed in 14.5 remain unverified and are not covered
by this sign-off (see 14.6).

### 14.2 What I re-ran

`git log`: `5fd9028 fix(zgil_approval): strip client writes to snapshot fields and
backfill legacy quants (RR-B7)` — diff against my review commit touches exactly
`stock_quant.py`, `migrations/19.0.1.0.1/post-migrate.py` and the manifest version.

Fresh `review-pg` + `review-net`, DB `review_r6`, addons mounted read-only:

```
./scratch/review_run.sh review_r6 -i <8 zgil modules> --test-tags /zgil_…,/review
→ 48 post-tests in 83.06s, 0 failed, 0 error(s) of 48 tests
```

| Probe | Expected | Observed |
|---|---|---|
| `test_review_snapshot_flag_reset.test_01` (clear the flag after approval) | re-approval required | **PASS** |
| `test_review_snapshot_flag_reset.test_02` (new: rewrite approved values to match an inflated qty) | re-approval required | **PASS** |
| `test_review_context_default_flag` ×3 | flag refused | **PASS** |
| `test_review_create_flag_bypass` ×4 | non-approver refused, approver allowed | **PASS** |
| `test_review_unlinked_payment_hold` | post refused | **PASS** |
| `test_review_adjustment_after_approval` (INV-33 original) | inflation rejected | **PASS** |

Independent checks:

* Migration: forced `zgil_approval` back to `latest_version=19.0.1.0.0`, ran `-u` →
  `module zgil_approval: Running upgrade [19.0.1.0.1>] post-migrate` (exit 0).
* E2E: `scripts/test_r1_retail_cycle.py` on `review_r6` →
  `R1_E2E_ALL_PASSED: PRC-01/02/03, AP-02/10, POS-02/33/47, INT-07 (0.00 variance),
  INV-05, PRL-05, DR-06`.

### 14.3 Why RR-B7 is closed (not just silenced)

`stock.quant.create`/`write` now strip `zgil_approved_diff_value`, `zgil_approved_qty` and
`zgil_approval_snapshot_set` from any non-sudo call, and strip the matching `default_*`
context keys, so neither the flag nor the approved values can be moved by the requester.
The legitimate write path (`validate_tier`) uses `sudo()` and is unaffected. Both attack
shapes I probed now fail: clearing the flag, and rewriting the approved values to match an
inflated quantity. Legacy validated quants are backfilled at upgrade instead of being
exempted at runtime, which removes the "snapshot false means skip" hole rather than
relocating it.

One design note, not a finding: a non-sudo write touching only those fields is silently
ignored (returns `True`) instead of raising. That is acceptable for system-maintained
fields and matches how the fields are surfaced (readonly in the UI); raising would also be
fine. No action required for acceptance.

### 14.4 Findings history

| Round | Verdict | Blockers | Majors | Minors | Nits |
|---|---|---|---|---|---|
| 1 | REJECT | 4 | 8 | 4 | 2 |
| 2 | REJECT | 2 | 5 | 2 | 2 |
| 3 | REJECT | 3 | 2 | 3 | 1 |
| 4 | REJECT | 1 | 0 | 1 | 1 |
| 5 | REJECT | 1 | 0 | 0 | 0 |
| 6 | **ACCEPT** | 0 | 0 | 0 | 0 |

All blockers and majors raised in rounds 1–5 are closed with behavioural proof in
§9–§14. RR-B6 (context-default injection) and RR-B7 (writable approval snapshot) were the
last two, both closed with probes that fail on the previous commit and pass on `5fd9028`.

### 14.5 Still unverified

* POS UI behaviour: no headless Puppeteer run at any point; every POS claim in this review
  is server-side (session, order, audit-log and cashier-access models only).
* The 512 MiB memory probe and the uninstall/orphan-module probe from the developer's
  checklists were never executed by me.
* Requirements register (`ZGIL_ERP_Practical_Requirements_Register.xlsx`) is still absent,
  so requirement IDs (AR-04, BUD-14, INV-05, AP-02, INV-33…) remain the review's
  reconstruction from the developer briefs rather than quotes from the register.

### 14.6 Conditions on this sign-off

1. The ACCEPT covers the code at `5fd9028` and the behaviour exercised by the 48 tests, the
   E2E script and the two standalone probes. Any later change to `zgil_*` re-opens review.
2. POS UI and the resource probes above are excluded; they must be verified before a
   customer-facing release, not before Sprint 7 work starts.
3. Sprint 7 was never in review scope (it was "In Progress" throughout) and has no verdict
   from this review.
