# Sprint 7 Review — AP/AR & Procurement Depth (Finance Pro)

Reviewer: tester/reviewer agent. Scope: Sprint 7 (developer brief "Done") **and** regression of
Sprints 1–6, whose ACCEPT in `docs/reviews/sprint-6-review.md` §14 is conditional on no later
change to `zgil_*` (§14.6 condition 1 — Sprint 7 changed `zgil_purchase_ext`, `zgil_sales_ext`,
`zgil_finance_ext` and `zgil_payment_order_approval`, so that sign-off is re-opened by design).

Code under review: working tree at `23e5e50 feat(sprint-7): package Finance Pro modules into
tenant image/catalog and add PRC-09/CRM-21/AP-10 behavioral tests`, plus the 16 modified and 19
untracked paths that the tenant image was built from (`odoo-tenant:19.0`, built 2026-12-04
08:15 UTC).

---

## 15.1 Verdict

**REJECT — 2 blockers / 2 majors / 4 minors / 1 nit.**

Sprint 7's happy paths are real: all 47 modules of `PLAN-FINANCE` install on Odoo 19.0 CE, the
AP-10 payment-order approval gate holds against direct state writes, a revised PO does demand a
fresh tier approval, and the 48 Sprint 1–6 tests still pass. But the headline control of the
sprint — the confirmed-PO revision lock (PRC-09) — can be released by the caller, and the
committed tree cannot install `saas_master` at all.

---

## 15.2 What I re-ran

Fresh `review-pg` (postgres:16) + `review-net`, repo addons mounted read-only, empty DBs.

```
./scratch/review_run.sh review_r7 -i zgil_approval,zgil_stock_ext,zgil_pos_ext,\
zgil_finance_ext,zgil_purchase_ext,zgil_sales_ext,zgil_budget,zgil_payment_order_approval \
--test-tags /zgil_approval,/zgil_stock_ext,/zgil_pos_ext,/zgil_finance_ext,\
/zgil_purchase_ext,/zgil_sales_ext,/zgil_budget,/zgil_payment_order_approval,/review
→ 50 post-tests in 76.22s, 0 failed, 0 error(s) of 50 tests
```

| Suite | Tests | Result |
|---|---|---|
| `zgil_approval` | 14 | 0 failed |
| `zgil_budget` | 19 | 0 failed |
| `zgil_finance_ext` (incl. AP-04/AP-12/TAX-04) | 10 | 0 failed |
| `zgil_payment_order_approval` (AP-10) | 3 | 0 failed |
| `zgil_pos_ext` | 10 | 0 failed |
| `zgil_purchase_ext` | 5 | 0 failed |
| `zgil_sales_ext` (incl. CRM-21) | 20 | 0 failed |
| `zgil_stock_ext` | 11 | 0 failed |

That is the 48 tests accepted in §14 unchanged plus the two new Sprint 7 tests
(`test_03_po_revision_clears_tier_reviews_and_preserves_chatter`,
`test_04_crm21_discount_tier_threshold`). **Sprints 1–6 are not regressed by their own suites.**

Additional runs:

| Check | Command | Result |
|---|---|---|
| `PLAN-FINANCE` module list installs | `-i <47 module_names of saas_plan_finance_pro>` on empty `review_fin` | **47/47 installed**, 133 modules total; only `saas_client`'s fail-closed guard fired (expected on a DB with no `saas_client_config` seed) |
| HEAD self-consistency | `git worktree add` at `23e5e50`, `-i saas_master` | **fails** — `ValueError: Invalid field 'memory_limit' in 'saas.plan'` (`scratch/review-head-install.log`) |
| Working tree self-consistency | `-i saas_master` from the working tree | **passes**, `Modules loaded.` (`scratch/review-wt-install.log`) |
| PRC-09 probes | `odoo shell` + new test file, DB `review_r8` | **2 failed, 0 error(s) of 6 tests** |
| AP-10 probes | `odoo shell` on `review_r7` | gate holds (below) |

---

## 15.3 Findings

| ID | Severity | Area | Req | Finding | Evidence |
|---|---|---|---|---|---|
| **S7-B1** | **Blocker** | Procurement | PRC-09 | The revision lock is released by a context key the caller controls: `write()` skips its guard whenever `zgil_revision_unlock` is truthy in `self.env.context`. The same user, same record, only the key differs: without it `ValidationError`, with it the price is rewritten and the PO total changes from 100.00 to 1000.00. | `zgil_purchase_ext/models/purchase_order.py:84-85`; probe `test_02_context_unlock_key_must_not_release_the_lock` → `AssertionError: Exception not raised`; `scratch/probe-s7h.log`: `PRC09-no-key-price-write: BLOCKED ValidationError`, `PRC09-with-key-price-write: SUCCEEDED total=1000.00` |
| **S7-B2** | **Blocker** | Release integrity | — | `HEAD` cannot install `saas_master`: commit `23e5e50` ships `saas_master_bootstrap.xml` referencing `memory_limit`/`cpu_limit`, but the field definitions are still uncommitted (`HEAD:…/models/saas_plan.py` contains neither). A clean checkout of the reviewed commit cannot start the platform. | `git show HEAD:…/saas_plan.py \| grep -c memory_limit` → `0`; `git show HEAD:…/saas_master_bootstrap.xml \| grep -c memory_limit` → `5`; `-i saas_master` at HEAD → `ValueError: Invalid field 'memory_limit' in 'saas.plan'` |
| **S7-M1** | Major | Procurement | PRC-09 | The lock covers writes to existing lines only. A new line can be added to a confirmed PO with no revision and no re-approval, changing the committed amount (100.00 → 5100.00 in the probe): `purchase.order.line.create()` has no guard. | `zgil_purchase_ext/models/purchase_order.py:84-105`; probe `test_03_new_line_on_confirmed_po_must_require_revision` → `AssertionError: Exception not raised`; `scratch/probe-s7h.log`: `PRC09-add-line-to-confirmed: SUCCEEDED total=5100.00` |
| **S7-M2** | Major | Release integrity | — | The 19 third-party modules Sprint 7 depends on are untracked (`account_payment_order`, `account_payment_mode`, `account_payment_partner`, `customer_statement`, `mis_builder`, `bi_sql_editor`, `base_tier_validation`, `purchase_tier_validation`, …). The image was built from this working tree, so it works today, but a fresh clone cannot build or provision `PLAN-FINANCE`. | `git status --porcelain addons/third_party` → 19 `??` entries; image `odoo-tenant:19.0` contains them |
| **S7-m1** | Minor | Test claims | — | The implementation plan's verification line overstates the suites: `zgil_finance_ext` 7 (actual 5 developer tests + 1 review probe), `zgil_purchase_ext` 4 (actual 3), `zgil_sales_ext` 6 (actual 5). | `ZGIL_ERP_IMPLEMENTATION_PLAN.md:176` vs `grep -c "def test_" addons/shared/<mod>/tests/*.py` |
| **S7-m2** | Minor | Sales | CRM-21 | The discount-approval tier ships `active=False` and there is no setting, view or upgrade step that enables it; the developer's test switches it on with a direct `write`. Out of the box the CRM-21 control does not exist on a tenant. | `zgil_sales_ext/data/zgil_sales_tier_data.xml:11`; `test_04_crm21_discount_tier_threshold` calls `tier_def.write({"active": True})` first |
| **S7-m3** | Minor | Procurement | PRC-15 | "Scheduled deliveries" is a free-text `Char` note on the PO line; there is no split-delivery scheduling, no per-date quantities, and nothing consumes the note. Requirement coverage is nominal. | `zgil_purchase_ext/models/purchase_order.py:71-75`; only usages are the field, its two view tags and a test write |
| **S7-m4** | Minor | AR/AP | AR-09, AP-16 | The plan claims `account_payment_order + customer_statement integrated and verified`. `customer_statement` is installed but there is no ZGIL code, view or test touching it anywhere in `addons/shared`; the "verified" half of that claim is unsupported. | `grep -rn customer_statement addons/shared` → only the `saas_master_bootstrap.xml` module list |
| **S7-n1** | Nit | Docs | — | `zgil_purchase_ext` manifest still advertises only "PRC-01, PRC-03" although the module now carries PRC-07/09/10/12/15. | `zgil_purchase_ext/__manifest__.py:6` |

### What held up (verified, not just read)

* **AP-10 payment-order gate.** `draft2open()` without approval → `ValidationError: Payment order
  PAY0002 requires tier validation before confirmation.`; a direct `write({"state": "open"})` and
  `write({"state": "generated"})` are both refused by `base_tier_validation`; after approval
  `draft2open()` succeeds and the order reaches `open`. (`scratch/probe-s7c.log`)
* **PRC-09 re-approval after a revision.** Validated PO → confirm → `action_create_revision()` →
  `state=draft, zgil_revision=1, need_validation=True, review_ids=0`, and the next
  `button_confirm()` raises `ValidationError` (Reviews pending). The developer's test_03 assertion
  matches real behaviour. (`scratch/probe-s7c.log`)
* **AP-04 / AP-12 / TAX-04** (`test_05`): 5% qty/price tolerance passes at +4% and flags at +10%,
  supplier advance links to the PO and increments `zgil_advance_payment_count`, WHT certificate
  numbering + QWeb HTML/PDF render all pass.
* **`PLAN-FINANCE` packaging:** all 47 listed modules, including the four OCA bank-payment modules
  and the `om_*` Odoo-Mates modules (`om_account_asset 1.3.0`, `om_account_followup 1.1.1`, …),
  install cleanly together on 19.0 CE. Plan-level `memory_limit`/`cpu_limit` are wired through
  `saas.tenant` → agent `docker_service.py` (`mem_limit`/`nano_cpus`), not decorative.

---

## 15.4 Regression: Sprints 1–6

The §14 ACCEPT conditions re-open on any `zgil_*` change, and Sprint 7 touched four of the eight
accepted modules. Re-running the full accepted set shows **no regression**: 48/48 accepted tests
pass on the new code, including every adversarial `/review` probe that gated rounds 1–6
(credit-override create/context bypasses, budget flag injection, unlinked payment hold, snapshot
flag reset, POS cashier warehouse scoping, INV-05 move leak rules).

Also re-checked: `odoo-tenant:19.0` still contains all ten `addons/shared` modules and all
`third_party` modules required by the plan; the approval/stock migrations from §14 are still the
only ones (`19.0.1.0.1`), and no Sprint 7 module ships a migration.

The Sprint 6 ACCEPT stands **for the behaviour exercised by those 48 tests**, but the overall
project verdict is REJECT because Sprint 7's own control fails and the commit is not deployable.

---

## 15.5 Gap hunt (Sprint 7 claims vs. implementation)

| Claim | Status |
|---|---|
| Payments & statements integrated/verified (AP-09..11, AR-09, AP-16) | AP-10 verified; statements unverified (S7-m4) |
| 3-way tolerance % (AP-04), PO link on advances (AP-12), WHT certificates (TAX-04) | Verified by test_05 |
| PO revision lock + re-approval (PRC-09) | Re-approval works; **lock is bypassable (S7-B1, S7-M1)** |
| Mandatory cancel reason (PRC-10) | Verified by test_02 |
| Supplier scorecard (PRC-07), outstanding PO view (PRC-12) | Present (model + view + measure), exercised only as far as test_02 writes |
| Scheduled deliveries (PRC-15) | Note field only (S7-m3) |
| Credit-override approval (AR-05), quote discount tiers (CRM-21) | AR-05 verified in Sprint 6; CRM-21 works only once manually activated (S7-m2) |
| Verified test counts 7/4/6 | 6/3/5 (S7-m1) |
| Package into tenant image/catalog | Image OK; modules untracked and HEAD uninstallable (S7-B2, S7-M2) |

---

## 15.6 Still unverified

* POS UI behaviour — still no headless Puppeteer run (§14.5). Unchanged by Sprint 7.
* `customer_statement` / `om_account_followup` / `om_account_cash_forecast` actual behaviour on a
  provisioned Finance Pro tenant: installed only, never exercised.
* Live tenant provisioning through the `saas-agent` (`PLAN-FINANCE` created from
  `odoo_template_finance`): the template DB rejects direct connections, so I could not confirm its
  module contents; provisioning was not run against the production stack (read-only rule).
* 512 MiB / 1 GiB memory probes and the uninstall/orphan probe — still not executed.

---

## 15.7 Fix tickets

1. **[S7-B1]** Stop trusting `zgil_revision_unlock` from context. Gate the revision path on a
   server-side fact (a flag set by `action_create_revision` and consumed inside it, a sudo-only
   call, or a dedicated wizard method) and strip the key from client context exactly as the
   approval module strips its `default_*` keys. Probe `test_02` must pass unmodified.
2. **[S7-M1]** Guard line creation on confirmed/locked POs (`purchase.order.line.create`) the same
   way as writes, or recompute and invalidate tier validation when lines are added. Probe `test_03`
   must pass unmodified.
3. **[S7-B2/S7-M2]** Commit the working tree: `saas_master` model/views/cron + `docker-compose.yml`,
   `odoo.conf`, `requirements.txt`, `seed_template_db.py`, the agent files, **and** the 19
   untracked third-party modules. Then re-run `-i saas_master` from a clean checkout.
4. **[S7-m2]** Decide CRM-21's intended default: ship the tier active for the Finance Pro/Retail
   plans, or add a setting/view that activates it, and test the shipped default.
5. **[S7-m3]** Either implement PRC-15 (per-date quantities / multiple scheduled dates) or narrow
   the requirement to "delivery note" in the plan.
6. **[S7-m4]** Either add a behavioural test for the statement modules or drop "verified" from the
   plan line.
7. **[S7-m1, S7-n1]** Correct the test counts and the module summary.

---

## 15.8 Re-review checklist (Sprint 7, round 2)

1. Recreate `review-pg`/`review-net`; fresh DB; run the `-i` + `/review` command in §15.2 →
   expect **53 tests, 0 failed** (50 + this round's 3 probes).
2. `test_review_prc09_revision_lock` (unmodified) must pass all three cases, including the
   positive control `test_01`.
3. Re-run the three probes as *non-superuser* users with stock rights, not only as admin.
4. `git worktree add` at the fix commit, `-i saas_master` on an empty DB → must load.
5. `git status` must show no untracked `addons/third_party/*` module needed by `PLAN-FINANCE`;
   `-i <47 plan modules>` on an empty DB → 47/47.
6. Re-run the R1 retail E2E (`scripts/test_r1_retail_cycle.py`) on a scratch DB.
---

## 16. Round 2 — re-review after the fix pass (`82a5322`)

Code under review: `82a5322 fix(sprint7): close PRC-09 lock bypasses and commit saas_master +
third_party addons` (child of the reviewed `23e5e50`). Round-1 probes were run **unmodified**.

### 16.1 Verdict (round 2)

**REJECT — 0 blockers / 1 major / 4 minors / 1 nit.**

All four round-1 blockers/majors are fixed and verified behaviourally, and Sprints 1–6 stay green.
It is not an ACCEPT because round-1 checklist item 3 (probes as a non-superuser) exposed a defect
that makes the primary procurement action fail for procurement roles, and tickets 4–7 of §15.7
(the four minors and the nit) were not addressed.

### 16.2 What I re-ran

Fresh `review-pg` (postgres:16) + `review-net`, repo `addons/` mounted read-only, empty DBs.

| Check | Command | Result |
|---|---|---|
| Full suite, round-1 probes unmodified | `-i <8 zgil modules> --test-tags /zgil_…,/review` on `review_r9` | **0 failed, 0 error(s) of 53 tests** (`scratch/review-r9.log`) — 50 accepted + the 3 PRC-09 probes, all three now passing |
| Non-superuser probes | `odoo shell` on `review_r9`, script `scratch/probe_s7j.py` | lock holds for a purchase officer; **PO confirm blocked** — see S7r2-M1 (`scratch/probe-s7j.log`) |
| Clean-checkout install | `git worktree add --detach <fix-tree> 82a5322`; `-i saas_master` on empty `review_fix` | **`Modules loaded.`** (`scratch/review-fix-install.log`) — was a `ValueError` at HEAD in round 1 |
| Release completeness | `git status --porcelain addons/third_party` | **0 untracked** entries; clean checkout carries **40** third-party module dirs |
| `PLAN-FINANCE` install | `-i <47 module_names of saas_plan_finance_pro>` on empty `review_fin2` | **47/47 `installed`**, 0 in any other state; only `saas_client`'s fail-closed guard fired |
| Retail E2E | `scripts/test_r1_retail_cycle.py` via `odoo shell` on `review_r10` (29-module retail plan) | **`R1_E2E_ALL_PASSED`** — PRC-01/02/03, AP-02/10, POS-02/33/47, INT-07 (0.00 variance), INV-05, PRL-05, DR-06 (`scratch/review-r10-e2e.log`) |
| New round-2 probe, full suite | same 8-module install on `review_r11` incl. `test_review_prc09_officer_rights` | **0 failed, 1 error(s) of 55 tests** — the single error is S7r2-M1 (`scratch/review-r11.log`) |

### 16.3 Round-1 findings — disposition

| ID | Status | Verification |
|---|---|---|
| **S7-B1** context key releases the revision lock | **Fixed** | `with_context(zgil_revision_unlock=True)` now raises `ValidationError`; `test_02` passes unmodified; unprivileged `PROBE officer-with-key-price-write: BLOCKED ValidationError`. The key is gone from `purchase_order.py` entirely rather than filtered. |
| **S7-B2** `saas_master` uninstallable from HEAD | **Fixed** | `saas_plan.memory_limit`/`cpu_limit` committed (`saas_plan.py:24-37`); clean checkout at `82a5322` installs `-i saas_master` to `Modules loaded.` |
| **S7-M1** new line on a confirmed PO bypasses the lock | **Fixed** | `purchase.order.line.create()` guard added (`purchase_order.py:91-113`); `test_03` passes unmodified; `PROBE officer-add-line-to-confirmed: BLOCKED ValidationError`; positive control `PROBE officer-add-line-after-revision: SUCCEEDED total=320.00` |
| **S7-M2** 19 third-party modules untracked | **Fixed** | all committed; `git status --porcelain addons/third_party` → 0 entries; 47/47 `PLAN-FINANCE` install from the clean checkout |
| **S7-m1** plan overstates test counts | **Open** | `ZGIL_ERP_IMPLEMENTATION_PLAN.md:170` still says `7 / 4 / 6 tests`; the developer suites are 5 / 3 / 5 |
| **S7-m2** CRM-21 tier ships inactive | **Open** | `zgil_sales_ext/data/zgil_sales_tier_data.xml:11` still `active=False`; no setting/view/upgrade step activates it |
| **S7-m3** PRC-15 is a free-text note | **Open** | `purchase_order.py:71-75` unchanged; no per-date quantities |
| **S7-m4** `customer_statement` "verified" claim | **Open** | `ZGIL_ERP_IMPLEMENTATION_PLAN.md:166` still "integrated and verified"; no ZGIL code or test touches it |
| **S7-n1** manifest summary lists only PRC-01/PRC-03 | **Open** | `zgil_purchase_ext/__manifest__.py:6` unchanged |

**Positive control on the lock (new this round).** The fix did not buy the lock by breaking the
revision path: an officer may still run `action_create_revision()` (`state=draft rev=1`), then edit
the price (`SUCCEEDED total=120.00`) and add a line (`SUCCEEDED total=320.00`). `test_02` asserts
both halves.

### 16.4 New finding

| ID | Severity | Area | Req | Finding | Evidence |
|---|---|---|---|---|---|
| **S7r2-M1** | **Major** | Procurement / Budget | PRC-01, AP-02 | Once `zgil_budget` is installed, **no non-admin user can confirm a purchase order**. `purchase.order.button_confirm()` calls `_enforce_zgil_overrun_policy()`, which searches `crossovered.budget.lines` in the caller's environment; the only ACL granting read is `Accounting/Administrator`. A purchase officer — and a purchase manager holding `account.group_account_user` — gets `AccessError` before the order ever reaches `purchase`. This affects the Finance Pro plan (which installs `zgil_budget`) and the retail plan's procurement flow. | `zgil_budget/models/purchase_budget_control.py:122-157` → `zgil_budget/models/crossovered_budget.py:250`; `PROBE officer-confirm: BLOCKED AccessError: You are not allowed to access 'Budget Line' (crossovered.budget.lines) records.`; `PROBE purchase-manager+account-user-confirm: BLOCKED AccessError: Uh-oh! Looks like you have stumbled upon some top-secret records.`; test `test_01_purchase_officer_can_confirm_po` → `AccessError ... This operation is allowed for the following groups: - Accounting/Administrator` (`scratch/review-r11.log:review_r11`) |

This is pre-existing `zgil_budget` code surfaced by the round-1 checklist, not a Sprint 7
regression; it is reported rather than patched, per the read-only rule.

### 16.5 What held up (verified, not just read)

* **Sprint 7's two headline controls now behave as specified**: the confirmed-PO revision lock
  blocks price edits (plain or with the context key) and line additions for admin *and* for an
  unprivileged purchase officer, and a revision reopens both while resetting tier approval
  (round-1 evidence, re-confirmed by `test_03`/`test_02`).
* **Sprints 1–6 not regressed**: 53 of 55 tests green on a fresh DB; the only failure is the new
  S7r2-M1 probe.
* **Retail E2E green end-to-end** on an l10n_ng company: PRC-01/02/03, AP-02/10, POS-02/33/47,
  INT-07 0.00 variance, INV-05 warehouse isolation, PRL-05 cashier delete block, DR-06 history.

### 16.6 Still unverified

* POS UI/asset behaviour, statement/follow-up/cash-forecast behaviour, 512 MiB / 1 GiB memory
  probes, uninstall/orphan probe — unchanged from §15.6.
* `odoo_template_finance` still rejects direct connections, so live tenant provisioning from the
  template was not exercised.
* No browser/UI pass was run (headless Puppeteer only, per project rules).

### 16.7 Fix tickets (round 3)

1. **[S7r2-M1]** Make the budget overrun read privileged (`sudo()`/`with_user(SUPERUSER_ID)` the
   `search`, or grant a read record rule to `purchase.group_purchase_user`), and add a role test
   that confirms a PO as a plain purchase officer on a DB with `zgil_budget`.
   `test_01_purchase_officer_can_confirm_po` must pass unmodified.
2. **[m1, m4, n1]** Correct the test counts (`5 / 3 / 5` plus review probes), drop "verified" from
   the `customer_statement` line or add a behavioural test, and update the manifest summary.
3. **[m2]** Decide CRM-21's shipped default and test it.
4. **[m3]** Implement PRC-15 per-date quantities or narrow the requirement in the plan.

### 16.8 Re-review checklist (round 3)

1. Fresh DB, `-i <8 zgil modules> --test-tags /zgil_…,/review` → expect **55 tests, 0 failed,
   0 errors** (this round's two officer probes included).
2. Re-run `scratch/probe_s7j.py`: officer / manager confirm must `SUCCEEDED`; the three lock
   probes must stay `BLOCKED`; revision positive control must stay `SUCCEEDED`.
3. `-i saas_master` and `-i <47 plan modules>` from a clean checkout must still load.
4. `scripts/test_r1_retail_cycle.py` on a retail-plan DB must print `R1_E2E_ALL_PASSED`.
5. Confirm tickets m1–m4/n1 are closed in the docs/manifest.

---

## 17. Round 3 — re-review after the fix pass (`dea7cb8`)

Code under review: `dea7cb8 fix(sprint7-r3): resolve S7r2-M1 non-admin PO confirm, CRM-21 default,
and doc/manifest tickets` (child of the round-2 review commit `0765fe9`). Round-2 probes and the
whole accepted suite were run **unmodified**.

### 17.1 Verdict (round 3)

**REJECT — 0 blockers / 0 majors / 1 minor / 0 nits.**

Every round-2 blocker and major is now fixed and verified behaviourally, including the one that
forced the last REJECT. The only open ticket is a documentation count in the plan (S7-m1). The
CRM-21 delivery finding raised earlier in this round was withdrawn: the owner confirmed on
2026-12-07 that the platform is still in development with **no active or provisioned tenants**, so
fresh installs are the only path that exists (see §17.4).

### 17.2 What I re-ran

Fresh `review-pg` (postgres:16) + `review-net`, repo `addons/` mounted read-only, empty DBs. All
round-2 test files and probes were executed unchanged.

| Check | Command | Result |
|---|---|---|
| Full suite (55 tests, incl. round-2 officer probes) | `-i <8 zgil modules> --test-tags /zgil_…,/review` on `review_r12` | **0 failed, 0 error(s) of 55 tests** (`scratch/review-r12.log:1794`) |
| Non-superuser behaviour | `odoo shell` on `review_r12`, script `scratch/probe_s7k.py` | officer **and** purchase-manager confirm `SUCCEEDED`; three lock probes `BLOCKED ValidationError`; revision controls `SUCCEEDED`; budget-block positive control `BLOCKED` (`scratch/probe-s7k.log`) |
| Clean-checkout install | `git worktree add --detach scratch/fix-tree3 dea7cb8`; `-i saas_master` on empty `review_fix3` | **`Modules loaded.`** (`scratch/review-fix3-install.log:656`) |
| Release completeness | `git status --porcelain addons/third_party` | **0** untracked entries; clean checkout carries **40** third-party module dirs |
| `PLAN-FINANCE` install | `-i <47 plan modules>` from the clean checkout on empty `review_fin3` | **47/47 `installed`**, 0 in any other state; includes `customer_statement`, `zgil_budget`, `zgil_payment_order_approval` |
| Retail E2E | `scripts/test_r1_retail_cycle.py` on `review_r13` (29-module retail plan) | **`R1_E2E_ALL_PASSED`** — PRC-01/02/03, AP-02/10, POS-02/33/47, INT-07 (0.00 variance), INV-05, PRL-05, DR-06 (`scratch/review-r13-e2e.log`) |
| CRM-21 upgrade path | record set `active=False`, then `-u zgil_sales_ext`, then read back | **still `active=False`** — expected; moot, no tenant is provisioned (`scratch/review-crm21-upgrade.log`) |

**Note on the working tree.** The checkout was clean when this round started and is **not** clean
now: uncommitted Sprint 8 edits (`zgil_pos_ext`, `zgil_stock_ext` INV-20 fields, `zgil_reporting`,
`Dockerfile.tenant`) appeared in the working tree at ~06:25Z, mid-run. My first retail E2E attempt
mixed that code with a DB installed from `dea7cb8` and died on `column "zgil_discrepancy_reason"
of relation "stock_picking" does not exist`; rerunning install-free E2E from the clean checkout
passed. Every result above describes `dea7cb8`; the uncommitted work is outside this review.

### 17.3 Round-2 findings — disposition

| ID | Status | Verification |
|---|---|---|
| **S7r2-M1** no non-admin could confirm a PO with `zgil_budget` | **Fixed** | budget read is now privileged (`crossovered_budget.py:250` `self.sudo().search`, plus `sudo()` on the `BudgetLine` recordset in `purchase_budget_control.py:54,124`); `PROBE officer-confirm: SUCCEEDED state=purchase picking=True`; `PROBE purchase-manager+account-user-confirm: SUCCEEDED`; `test_01_purchase_officer_can_confirm_po` passes unmodified (55/55) |
| **S7-m1** plan overstates test counts | **Still open** | `ZGIL_ERP_IMPLEMENTATION_PLAN.md:170` now says `5 / 3 / 5 / 5`. Actual developer suites: `zgil_finance_ext` 5, **`zgil_payment_order_approval` 1**, **`zgil_purchase_ext` 3** (+5 review probes), `zgil_sales_ext` 5 |
| **S7-m2** CRM-21 tier ships inactive | **Fixed for new installs** | `zgil_sales_tier_data.xml` now `active` default `True`, global `company_id`; `test_04` asserts the shipped record is active and gates >10% quotes. An existing DB would keep it inactive; withdrawn as not applicable — see §17.4 |
| **S7-m3** PRC-15 is a free-text note | **Closed by narrowing** | plan now claims "delivery schedule / split note" and the manifest lists PRC-15; no per-date quantities exist and none are claimed |
| **S7-m4** `customer_statement` "verified" claim | **Fixed** | plan line 166 now says "installed in Finance Pro"; `customer_statement` actually reaches `installed` in the 47-module run |
| **S7-n1** manifest summary lists only PRC-01/PRC-03 | **Fixed** | `zgil_purchase_ext/__manifest__.py:6` now lists PRC-01/03/07/09/10/12/15 |

**Positive controls (all run as an unprivileged purchase officer).** The sudo budget read did not
turn the guard into a rubber stamp: with a `block`-policy budget line, `PROBE
officer-overrun-po-confirm: BLOCKED ValidationError: Budget overrun blocked for P00030`. The
revision path still reopens the lock (`state=draft rev=1`, price write `SUCCEEDED total=120.00`,
add line `SUCCEEDED total=320.00`), and the three lock probes stay blocked.

The new `_create_picking()` sudo override is not what attributes the receipt to the system user:
Odoo 19's `purchase_stock` already creates pickings with `SUPERUSER_ID` (`purchase_stock/
models/purchase_order.py:386`), so `picking_create_uid=__system__` is upstream behaviour, not a
regression from this commit.

### 17.4 Findings withdrawn (owner-confirmed not applicable)

**S7r3-m1 — CRM-21 default and `noupdate` — withdrawn.** The record sits inside
`<data noupdate="1">` (`zgil_sales_ext/data/zgil_sales_tier_data.xml:3`), so `-u zgil_sales_ext`
leaves an existing record untouched: on `review_r12`, `active=False` stayed `False` after the
update (`scratch/review-crm21-upgrade.log`). That only affects databases provisioned before this
commit. The owner confirmed on 2026-12-07 that the platform is in development with no active or
already-provisioned tenant, so every database is a fresh install and receives `active=True`
(`test_04_crm21_discount_tier_threshold`, 55/55 suite). Re-open this ticket before the first tenant
is provisioned if the default ever has to reach an existing database.

### 17.5 What held up (verified, not just read)

* **S7r2-M1 is genuinely closed**: a plain purchase officer and a purchase manager holding
  `account.group_account_user` both confirm a PO to `purchase`, with the receipt created, on a DB
  with `zgil_budget` installed.
* **The budget guard still bites**: the privileged read is read-only; block policy still raises for
  an unprivileged confirmer.
* **Sprint 7 controls unchanged**: revision lock blocks plain/keyed edits and line additions for an
  officer; `action_create_revision()` reopens both.
* **Sprints 1–6 not regressed**: 55/55 green, including all `zgil_approval`, `zgil_stock_ext`,
  `zgil_pos_ext` and `/review` probes.
* **Packaging holds**: clean checkout installs `saas_master` and all 47 Finance Pro modules; retail
  E2E passes end-to-end.

### 17.6 Still unverified

* POS UI/asset behaviour, statement/follow-up/cash-forecast behaviour, 512 MiB / 1 GiB memory
  probes, uninstall/orphan probe — unchanged from §15.6/§16.6.
* `odoo_template_finance` still rejects direct connections, so live tenant provisioning from the
  template was not exercised.
* CRM-21 on a multi-company database (the tier is shipped global) was not exercised.
* No browser/UI pass was run (headless Puppeteer only, per project rules).
* Whether `_create_picking()`'s sudo override is required at all: round 2 never reached it (the
  budget guard failed first), so its necessity is unproven; behaviour with it is correct.

### 17.7 Fix ticket (round 4)

1. **[S7-m1]** Correct the two remaining counts in `ZGIL_ERP_IMPLEMENTATION_PLAN.md:170`
   (`zgil_payment_order_approval` has 1 test, `zgil_purchase_ext` has 3 of its own plus 5 review
   probes), or state the counting rule explicitly.

### 17.8 Re-review checklist (round 4)

1. Fresh DB, `-i <8 zgil modules> --test-tags /zgil_…,/review` → expect **55 tests, 0 failed,
   0 errors**.
2. A fresh install must still ship the CRM-21 tier active (`test_04`). No upgrade path is required
   while no tenant is provisioned.
3. `scratch/probe_s7k.py` → officer/manager confirm `SUCCEEDED`, three lock probes `BLOCKED`,
   revision controls `SUCCEEDED`, overrun confirm `BLOCKED`.
4. `-i saas_master` and `-i <47 plan modules>` from the reviewed commit; retail E2E must print
   `R1_E2E_ALL_PASSED`.
5. Plan test counts must match the suites actually shipped.
