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
> **Prerequisite:** Your Master user must have the **Easorar Support (Tenant Apps Access)** group enabled under `Settings → Users & Companies → Users` (otherwise **Sync Plan Modules** and **Support Login (Apps)** are hidden). Tenants cannot install apps themselves.

#### Option A: Plan-Managed Install (`Sync Plan Modules` — Recommended)
Use this when the app should be managed as part of the tenant's subscription plan.
1. Add the required module(s) to the tenant's plan under `Easorar SaaS → Plans` (`module_catalog_ids` / `module_names`), **or** change the tenant's **Subscription Plan** to a plan that already includes them.
2. Open `Easorar SaaS → Tenants` and select the `Running` tenant.
3. Click **Sync Plan Modules**.
   - **Expect:** Master computes missing modules (`desired − installed`) and calls `POST /tenants/{tenant_id}/install-modules` on the host agent. The agent validates plan entitlement, verifies the module exists in the tenant DB/image, runs the install in a capped container, re-locks permissions (`demote_tenant_admin`), and restarts the tenant container.
   - **Downgrades:** Extra installed modules are **not** automatically uninstalled — they remain installed and are flagged in `downgrade_flag_modules` (`has_module_mismatch = True`) for manual review.

#### Option B: Ad-Hoc Install (`Support Login (Apps)`)
Use this for one-off installs or upgrades outside the plan sync workflow.
1. Open `Easorar SaaS → Tenants` and select the `Running` tenant.
2. Click **Support Login (Apps)**.
   - **Expect:** Opens the tenant via single-use HMAC SSO as `support@easorar.com` (`saas_client.group_easorar_support`) and records an entry in **Support Audit Log**.
3. Open the **Apps** menu inside the tenant and install or upgrade the module directly.
   - **Expect:** Module installs immediately. Note that protected core modules (`saas_client`, `zgil_theme`) cannot be uninstalled, and ad-hoc installs are not automatically tracked in `installed_plan_modules`.

---

## 6. Known Limits & Troubleshooting

### Known Limits
- **Downgrade Module Sync:** `Sync Plan Modules` installs missing plan modules and flags extra modules (`has_module_mismatch`) without automatically uninstalling existing modules.
- **Rate Limit:** Public `/saas/signup` is rate-limited to 5 attempts/hour/IP.

### Troubleshooting
- **Missing `Sync Plan Modules` / `Support Login (Apps)` Buttons:** Open `Settings → Users & Companies → Users` on Master, enable **Easorar Support (Tenant Apps Access)** on your user account, save, and refresh the tenant form.
- **Failed Provisioning / Backup Job:** Open `Easorar SaaS → Configuration → Audit Jobs`, inspect the error (auto-retries 3 times with 2m/10m backoff), fix the host/network issue, and click **Retry Job**.
- **Host Server Offline:** Open `Host Servers`, verify `agent_url` and `secret`, and click **Test Connection (Ping)**.
