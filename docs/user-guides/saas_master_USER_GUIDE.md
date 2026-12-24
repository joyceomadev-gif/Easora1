# Easorar SaaS Master Platform (`saas_master`) — End-User Guide

## 1. Overview
`saas_master` is the central control plane for the Easorar multi-tenant SaaS platform. It manages subscription plans, host servers, customer contracts and billing, automated tenant provisioning, public self-service onboarding, and the customer self-service portal (`/my/instances`).

> **Scope:** This guide covers only the custom features added or changed by this module. For standard features and out-of-the-box options that this module does not change, use the vendor's official user documentation with the built-in help in the application.

---

## 2. User Roles & Permissions
| Role / Group | Who It Is For | Key Capabilities |
|---|---|---|
| **System Administrator** (`base.group_system`) | Platform Owners / Ops | Full access to Tenants, Contracts, Plans, Host Servers, Audit Jobs, Database Templates, and Module Catalog; read-only on Support Audit Log. |
| **Easorar Support** (`saas_master.group_easorar_support`) | Support Engineers | Includes System Admin access plus **Support Login (Apps)** (`support@easorar.com`), **Sync Plan Modules**, and **Support Audit Log** access. |
| **Portal Customer** (`base.group_portal`) | Subscribed Customers | View own instances and contracts under `/my/instances`, launch **One-Click SSO**, and pay invoices under `/my/invoices`. |

---

## 3. Prerequisites & Configuration (Do This First)

### 3.1 Standard Easorar Master Data
1. **Company & Sales Journal (`Settings → Companies` & `Accounting → Configuration → Journals`):** Confirm the master company, currency, and at least one `Sales` (`sale`) journal for contract invoicing.
2. **Users (`Settings → Users & Companies → Users`):** Assign support engineers to `Easorar Support (Tenant Apps Access)` if they need Support SSO.

### 3.2 SaaS Platform Configuration
1. **Host Server (`Easorar SaaS → Configuration → Host Servers`):** Set `agent_url` (e.g., `http://saas-agent:8000`) and HMAC `secret` (matching `AGENT_SECRET`), then click **Test Connection (Ping)**.
   - **Expect:** Server status updates to `Online`.
2. **Database Templates & Plans (`Easorar SaaS → Plans`):** Verify the 6 bootstrapped plans (`PLAN-COMMERCE`, `PLAN-SERVICES`, `PLAN-RETAIL`, `PLAN-RETAIL-PLUS`, `PLAN-FINANCE`, `PLAN-WAREHOUSE`) and their template DBs / module catalogs.
3. **System Parameters (`Settings → Technical → Parameters → System Parameters`):** Set `saas.base_domain` (default `localhost`), `saas.registration_mode` (`public` / `invite` / `closed`), and `saas.owner_alert_email`.

---

## 4. Menu & Route Reference
| Menu Path / URL | What It Does |
|---|---|
| `Easorar SaaS → Tenants` | Manage tenant instances, lifecycle actions, SSO, backups, and module sync. |
| `Easorar SaaS → Contracts` | Manage customer subscriptions, expiry dates, user limits, and renewal invoices. |
| `Easorar SaaS → Plans` | Configure subscription plans, pricing, resource limits, and included modules. |
| `Easorar SaaS → Configuration → Host Servers` | Register and ping Docker host servers running the SaaS Agent. |
| `Easorar SaaS → Configuration → Audit Jobs` | Monitor queued/running/failed async provisioning, backup, suspend, and module-sync jobs. |
| `Easorar SaaS → Configuration → Database Templates` / `Module Catalog` | Manage template DBs and selectable modules. |
| `Easorar SaaS → Configuration → Support Audit Log` | *(Easorar Support only)* Audit trail of every Support SSO session. |
| `/`, `/saas/signup`, `/saas/provisioning/<token>`, `/my/instances` | Public landing, self-service signup, live provisioning status, and customer portal. |

---

## 5. Step-by-Step Workflows

### 5.1 Customer Self-Service Onboarding (`*Role: Public / Portal Customer*`)
1. Visit `/saas/signup`, choose a plan, enter company/user details, and pick a subdomain (3–23 chars, `[a-z0-9-]`).
   - **Expect:** Subdomain availability validates live; submitting creates a Partner, Portal User, `saas.contract`, `saas.tenant`, and queues a `create` job, redirecting to `/saas/provisioning/<access_token>`.
2. Wait for provisioning to finish (~10–15s).
   - **Expect:** Status transitions `Queued → Provisioning → Running`, and **Launch** opens the tenant via single-use SSO.

### 5.2 Tenant Lifecycle & Support (`*Role: System Admin / Easorar Support*`)
1. Open `Easorar SaaS → Tenants` and select a `Running` tenant.
2. Click **One-Click SSO Login** (admin) or **Support Login (Apps)** (*Easorar Support*).
   - **Expect:** Opens the tenant directly without password prompt; Support Login writes an audit row in **Support Audit Log**.
3. Click **Sync Plan Modules**, **Backup Now**, **Restart**, **Suspend**, **Resume**, or **Delete Instance** as needed.
   - **Expect:** Async jobs execute via `saas.job`; **Delete Instance** takes a safety backup before removing the container/DB.

### 5.3 Contract Billing & Auto-Renewal (`*Role: System Admin / Portal Customer*`)
1. *(System Admin)* Click **Create Invoice** on a `saas.contract` (or let the daily cron generate renewal invoices 3 days before expiry).
2. *(Portal Customer)* Pay the invoice via `/my/invoices`.
   - **Expect:** Once `payment_state == 'paid'`, `end_date` extends automatically (30 days or 1 year), syncs to the tenant, and resumes any `Suspended` / `Expired` tenant.

### 5.4 Adding Apps to Existing Tenants (`*Role: Easorar Support*`)

Tenants cannot install, upgrade, or uninstall apps from inside their own instance — the **Apps** menu, `ir.module.module` actions, and `module_*` toggles in Settings are locked down by `saas_client`. All post-onboarding app additions are performed by **Easorar Support** from `saas_master` using one of two methods.

#### Which Method Should You Use?
| Scenario | Recommended Method | Tracked in `installed_plan_modules`? | Brief Container Restart? | Audited in Support Audit Log? |
|---|---|---|---|---|
| Upgrading a tenant to a higher plan or adding an app to all tenants on a plan | **Option A: Sync Plan Modules** | Yes | Yes (automatic) | No (logged in tenant chatter) |
| One-off app install, custom module rollout, or urgent module upgrade for a single tenant | **Option B: Support Login (Apps)** | No | No (Odoo reloads registry in-place) | Yes (`support@easorar.com` SSO row) |

---

#### Prerequisites (Required for Both Methods)
1. **Assign the Support Role on Master:**
   - Open `Settings → Users & Companies → Users`.
   - Select your Master user account (e.g. `Administrator`).
   - Enable **`Easorar Support (Tenant Apps Access)`** (`saas_master.group_easorar_support`) and click **Save**.
   - Refresh the tenant page — both **Sync Plan Modules** and **Support Login (Apps)** will now appear in the top action bar.
2. **Confirm Tenant & Host Status:**
   - In `Easorar SaaS → Tenants`, confirm the tenant state is **`Running`**. (If `Suspended`, resume it first.)
   - Confirm the tenant's **Host Server** is **`Online`** (`Easorar SaaS → Configuration → Host Servers → Test Connection (Ping)`).
3. **Optional Safety Backup:**
   - Before installing major apps (e.g., Accounting, Inventory, Manufacturing, POS) on a production tenant, click **Backup Now** on the tenant form and verify the job succeeds under `Easorar SaaS → Configuration → Audit Jobs`.

---

#### Option A: Plan-Managed Install (`Sync Plan Modules` — Recommended)

Use this method when the app is part of the tenant's subscription plan entitlement and should stay in sync with billing.

##### Step 1: Identify the Module Technical Name
1. Go to `Easorar SaaS → Configuration → Module Catalog`.
2. Find the app(s) you want to install and verify the exact **`technical_name`** (e.g., `sale_management`, `purchase`, `stock`, `account`, `point_of_sale`, `project`, `hr_timesheet`, `zgil_approval`).
3. Confirm the module exists in the tenant Docker image (if a module is missing from the image, the agent will reject it during pre-flight validation).

##### Step 2: Update the Plan Entitlement
Choose whichever applies:
- **Add the app to the tenant's current plan (affects all tenants on that plan when synced):**
  1. Open `Easorar SaaS → Plans` and select the tenant's **Subscription Plan**.
  2. Add the app under **Module Catalog** (`module_catalog_ids`) — saving automatically updates the comma-separated `module_names` list.
- **Upgrade only this tenant to a higher plan:**
  1. Open `Easorar SaaS → Tenants` and select the tenant.
  2. Change **Subscription Plan** (`plan_id`) to the target plan that already includes the required apps, then click **Save**.
  3. Update the linked **Contract** (`contract_id`) pricing/user limit if applicable.

##### Step 3: Run `Sync Plan Modules`
1. On the tenant form (`Easorar SaaS → Tenants → <Tenant>`), click **Sync Plan Modules**.
2. Wait for the request to complete (up to ~10 minutes for large dependency trees; timeout is 650s).

**What happens behind the scenes:**
1. `saas_master` compares `plan_id.get_effective_module_list()` against `installed_plan_modules` and computes `missing = desired − current`.
2. Master calls `POST /tenants/{tenant_id}/install-modules` on the host agent with `{"plan_code": ..., "modules": missing}`.
3. The agent runs pre-flight checks:
   - Verifies the tenant database exists.
   - Calls `validate_plan_entitlement()` against `saas_master_db` to confirm every requested module is entitled by the plan.
   - Calls `validate_modules_in_db()` to confirm every module is known, installable, and present on disk in the tenant image.
4. The agent temporarily restores ownership of protected tables to the tenant DB role, runs module installation in a semaphore-capped one-shot container, **re-locks the database and runs `demote_tenant_admin()`** in a `finally` block (so `uid = 2` remains `base.group_erp_manager`), and restarts the tenant container.
5. Master updates `installed_plan_modules` and posts a confirmation message in the tenant chatter: *"Plan upgrade modules installed: ..."*.

##### Step 4: Verify the Result
1. Refresh the tenant form in Master and confirm the new module(s) appear in **Installed Plan Modules**.
2. Check the chatter log for the install confirmation message.
3. Click **One-Click SSO Login** to open the tenant as the customer admin and verify the new app icon appears in the Home Menu.

##### Handling Plan Downgrades
If you switch a tenant to a plan with **fewer** modules and click **Sync Plan Modules**:
- Extra installed modules are **never** automatically uninstalled (to prevent data loss).
- Master sets **`Module Mismatch` (`has_module_mismatch = True`)** and lists the extra modules in **`downgrade_flag_modules`**.
- A chatter warning is posted for manual review. Only uninstall extra modules manually via **Option B** after taking a backup and getting customer approval.

---

#### Option B: Ad-Hoc Install (`Support Login (Apps)`)

Use this method for one-off installs, pilot features, custom addons, or direct module upgrades that you do not want tied to a plan change.

##### Step 1: Launch Support SSO into the Tenant
1. Open `Easorar SaaS → Tenants` and select the `Running` tenant.
2. Click **Support Login (Apps)**.
3. A single-use, HMAC-signed SSO link (60-second expiry, single-use nonce) signs you into the tenant as **`support@easorar.com`** (`saas_client.group_easorar_support`, which implies `base.group_system`).
4. Master automatically records the session in `Easorar SaaS → Configuration → Support Audit Log`.

##### Step 2: Install or Upgrade the Module Inside the Tenant
1. From the tenant's Home Menu, open **Apps**.
2. If you don't see the module, remove the default **`Apps`** filter in the search bar (or click **Update Apps List** first if a new addon was recently added to the image).
3. Search for the module by name or technical name.
4. Click **Activate** (to install) or **Upgrade** (from the module's card `⋮` menu).
5. Wait for Odoo to finish reloading the registry and assets.

##### Step 3: Post-Install Check & Governance Notes
- **Tenant Admin Settings Access:** After the registry reloads, `saas_client`'s `_register_hook()` runs `_expose_module_settings_menus()`, automatically granting `base.group_erp_manager` access to allowlisted Settings menus (Sales, Accounting, Purchase, Inventory, POS, CRM, Project, Timesheets, HR, MRP, Website Settings, etc.) and required read/settings ACLs (`ir.actions.act_window`, `ir.actions.act_window.view`, `payment.*`, `decimal.precision`) without granting `Apps` or `base.group_system`.
- **Support User App Groups:** `_register_hook()` also runs `_ensure_easorar_support_user()`, automatically assigning installed app manager groups (including `point_of_sale.group_pos_manager`, `account.group_account_manager`, etc.) to `support@easorar.com` so Settings and app views open without ACL denials.
- **Module Manager Groups:** If a tenant admin still needs module-specific operational access (e.g., Approver/Manager), assign them that module's Manager group under `Settings → Users & Companies → Users` inside the tenant (non-protected groups can be assigned by the tenant admin too; keep **Role** set to **`User`**).
- **Protected Core Modules:** `saas_client` and `zgil_theme` **cannot** be uninstalled, even by Support.
- **Not Tracked on Master:** Ad-hoc installs do **not** update `installed_plan_modules` on the Master tenant record. Document any permanent paid add-on in the tenant chatter or linked contract so future operators know why it is installed.

---

#### Common Errors & Quick Fixes
| Symptom / Error | Cause | Fix |
|---|---|---|
| **Sync Plan Modules** or **Support Login (Apps)** button is missing | Master user lacks `saas_master.group_easorar_support` | Enable **Easorar Support (Tenant Apps Access)** on your Master user, save, and refresh. |
| `Tenant must be running to sync plan modules.` | Tenant is `Suspended`, `Draft`, `Provisioning`, or `Failed` | Resume or finish provisioning the tenant first. |
| `403 Plan entitlement validation failed` | Requested module is not included in the tenant's `plan_code` | Add the module to the plan in `Easorar SaaS → Plans` (or switch the tenant to a higher plan) and retry. |
| `400 Module pre-flight validation failed` | Unknown module name, uninstallable module, or missing from the tenant image | Double-check `technical_name` in `Module Catalog` and confirm the addon is built into the tenant Docker image. |
| Tenant admin cannot see the new app's **Settings** page | Tenant still running an older `saas_client` version or user lacks the app's Manager group | Upgrade `saas_client` on the tenant (`-u saas_client`) or restart the container, and verify the user has the app's Manager/Administrator role. |
| `Security Lockout: Module management is restricted to Easorar Support.` | Logged in as the tenant admin instead of `support@easorar.com` | Launch the tenant via **Support Login (Apps)** from Master instead of **One-Click SSO Login**. |

---

## 6. Known Limits & Troubleshooting

### Known Limits
- **Downgrade Module Sync:** `Sync Plan Modules` installs missing plan modules and flags extra modules (`has_module_mismatch`) without automatically uninstalling existing modules.
- **Rate Limit:** Public `/saas/signup` is rate-limited to 5 attempts/hour/IP.

### Troubleshooting
- **Missing `Sync Plan Modules` / `Support Login (Apps)` Buttons:** Open `Settings → Users & Companies → Users` on Master, enable **Easorar Support (Tenant Apps Access)** on your user account, save, and refresh the tenant form.
- **Failed Provisioning / Backup Job:** Open `Easorar SaaS → Configuration → Audit Jobs`, inspect the error (auto-retries 3 times with 2m/10m backoff), fix the host/network issue, and click **Retry Job**.
- **Host Server Offline:** Open `Host Servers`, verify `agent_url` and `secret`, and click **Test Connection (Ping)**.
