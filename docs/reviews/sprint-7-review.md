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
