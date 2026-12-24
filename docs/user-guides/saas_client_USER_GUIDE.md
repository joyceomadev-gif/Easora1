# Easorar SaaS Client Bridge (`saas_client`) — End-User Guide

## 1. Overview
`saas_client` runs inside every isolated customer tenant instance. It enforces subscription seat caps, blocks access when a subscription is suspended or expired, handles single-use HMAC-SHA256 SSO logins from the Master Portal, exposes module Settings safely to tenant admins, and protects core system configuration and module management from unauthorized changes.

> **Scope:** This guide covers only the custom features added or changed by this module. For standard features and out-of-the-box options that this module does not change, use the vendor's official user documentation with the built-in help in the application.

---

## 2. User Roles & Permissions
| Role / Group | Who It Is For | Key Capabilities & Restrictions |
|---|---|---|
| **Tenant Administrator** (`base.group_erp_manager`) | Customer's ERP Admin (`uid = 2` after onboarding) | Manage company details, email servers (`ir.mail_server`), business users & non-protected module manager groups within the plan's seat cap, and **allowlisted module Settings menus** (General, Accounting, Sales, Purchase, Inventory, POS, CRM, Project, Timesheets, HR, MRP, Website Settings). **Cannot** access **Apps**, install/uninstall modules (or toggle uninstalled `module_*` checkboxes in Settings), assign `base.group_system` / `saas_client.group_easorar_support`, edit security rules/models/group definitions, or modify `support@easorar.com`. |
| **Easorar Support** (`saas_client.group_easorar_support`) | Platform Support Engineers (`support@easorar.com`) | Implies `base.group_system` **plus** installed app manager groups (`SUPPORT_APP_MANAGER_GROUPS`: Accounting, Sales, Purchase, Inventory, POS, HR, Project, Timesheets, MRP, Website) assigned automatically so Settings and app views open cleanly. Exclusive access to **Apps**, module installation/upgrades, security groups, and visibility of support accounts. **SSO-only** (password, password reset, 2FA, and API keys are disabled). Excluded from tenant user quotas. |
| **Standard User** (`base.group_user`) | Day-to-day Tenant Staff | Normal ERP access; support accounts (`is_easorar_support=True`) are hidden from user lists. |

---

## 3. Prerequisites & Configuration (Do This First)

### 3.1 Standard Easorar Master Data
1. **Company & Email Server (`Settings → Companies` & `Settings → Technical → Outgoing Mail Servers`):** Configure tenant company details and SMTP if sending customer emails.
2. **Business Users (`Settings → Users & Companies → Users`):** Ensure at least one active non-support administrator remains enabled at all times (`_check_at_least_one_administrator`).
3. **App Manager Roles:** When onboarding or adding a new app, confirm the tenant admin holds the app's Manager/Administrator group (e.g., `Accounting = Administrator`, `Sales = Administrator`, `Inventory = Administrator`, `Purchase = Administrator`, `Point of Sale = Administrator`) so the corresponding tab appears inside **Settings**.

### 3.2 Automatic Hardening & Settings Exposure (`_register_hook`)
On every install, upgrade, and server startup (registry load), `saas.client.config._register_hook()` automatically runs:
1. **`_ensure_easorar_support_user()`:** Creates/updates `support@easorar.com` (`is_easorar_support=True`), clears any password, assigns `saas_client.group_easorar_support`, and grants manager groups for all currently installed apps in `SUPPORT_APP_MANAGER_GROUPS`.
2. **`_enforce_erp_manager_hardening()`:** Restricts `base.group_erp_manager` to read-only on core metadata/security models (`ir.rule`, `ir.model.access`, `ir.model`, `ir.model.fields`, `ir.module.module`, etc.) while keeping `perm_write=True` on `res.groups` so tenant admins can assign non-protected groups.
3. **`_expose_module_settings_menus()`:**
   - Adds `base.group_erp_manager` to allowlisted Settings menus (`SETTINGS_MENUS_FOR_ERP_MANAGER`, **excluding** `Apps` and `website.menu_website_add_features`).
   - Ensures `base.group_erp_manager` has ACLs for core models referenced by Settings & Payments:
     - `ir.actions.act_window` (read-only — required by `res.config.settings/onchange`)
     - `ir.actions.act_window.view` (read-only — required by `res.config.settings.cancel()`)
     - `payment.provider` (read/write/create/unlink)
     - `payment.method` (read/write/create/unlink)
     - `payment.token` (read-only)
     - `payment.transaction` (read/write/create)
     - `decimal.precision` (read/write)

### 3.3 Tenant Bridge Configuration
- `saas.client.config` is populated automatically during provisioning with `tenant_id`, `subdomain`, `master_url`, `secret_token` (or `SAAS_SSO_SECRET`), `max_internal_users`, `status`, and `expiry_date`.
- If `saas.client.config` is missing, the tenant fails closed (`status = suspended`, `max_internal_users = 0`).

---

## 4. Menu & Route Reference
| Menu Path / URL | Who Can Access | What It Does |
|---|---|---|
| `/saas/auth/sso` | Public (HMAC-verified) | Single-use SSO endpoint validating `token`, `login`, `ts` (±60s drift), `nonce`, `tenant_id`, active status/expiry, and HMAC-SHA256 signature before redirecting to `/web`. |
| `Settings → General Settings` & module `Settings` menus | Tenant Admin & Support | Opens `res.config.settings` for installed apps where the user holds the app's Manager group. Saving works via `.sudo()`; toggling uninstalled `module_*` checkboxes is blocked. |
| `Settings → Users & Companies → Users` | Tenant Admin & Support | Create/manage internal users within `max_internal_users` and assign non-protected app groups. |
| **Apps** menus (`base.menu_management`, etc.) | **Easorar Support only** | Hidden from tenant admins and regular users. |

---

## 5. Step-by-Step Workflows

### 5.1 Adding Users Within Seat Cap (`*Role: Tenant Administrator*`)
1. Open `Settings → Users & Companies → Users → New` and create an internal user (`share=False`).
2. Leave **Role** set to **`User`** (do not switch to **`Administrator`**, which maps to protected `base.group_system`).
3. Assign the required app roles (Sales, Accounting, Inventory, Purchase, POS, etc.) and click **Save**.
   - **Expect:** Succeeds as long as active non-support internal users `< max_internal_users`. Exceeding `max_internal_users` raises a quota error. Harmless no-op unlinks of `base.group_system` sent by Odoo's Role selector are allowed.

### 5.2 Updating Module Settings (`*Role: Tenant Administrator*`)
1. Open `Settings → General Settings` (or `<App> → Configuration → Settings`).
2. Select the app tab on the left (e.g., **Invoicing**, **Sales**, **Purchase**, **Inventory**, **Point of Sale**).
3. Update configuration fields and click **Save**.
   - **Expect:** Saves cleanly without requiring `base.group_system`. Attempting to enable an **uninstalled** `module_*` option raises `AccessDenied: Installing apps from Settings is restricted to Easorar Support.`

### 5.3 SSO Login & Subscription Lockout (`*Role: Tenant User / Support*`)
1. Launch the tenant from Master Portal `/my/instances` (or `Support Login (Apps)` in `saas_master`).
   - **Expect:** `/saas/auth/sso` verifies the single-use HMAC token and signs you in without a password prompt.
2. If the subscription expires or is suspended (`status != 'running'` or `expiry_date < today`):
   - **Expect:** Password logins and authenticated requests are blocked with `Access Denied` until the contract invoice is paid on the Master Portal.

### 5.4 Applying `saas_client` Updates to Existing Tenants (`*Role: Platform Ops*`)
When `saas_client` is updated on the server:
- **Fast apply (hook changes only):** Restart the tenant container so `_register_hook()` runs on startup and refreshes menus, ACLs, and `support@easorar.com`'s app manager groups.
- **Full module upgrade (XML/field/security changes):** Call the host agent endpoint `POST /tenants/{tenant_id}/upgrade-tenant` with `{"modules": ["saas_client"]}` (temporarily restores table ownership, runs `-u saas_client` safely, re-locks triggers/ownership, and restarts the container).

---

## 6. Known Limits & Troubleshooting

### Known Limits
- **Support Account Password/API Keys Disabled:** `support@easorar.com` (`is_easorar_support=True`) cannot use password login, password reset, 2FA, or API keys—SSO only.
- **Protected Modules:** `saas_client` and `zgil_theme` cannot be uninstalled from inside the tenant, even by Support.
- **Module Installations:** Adding new apps to a tenant must be done from `saas_master` (see `saas_master_USER_GUIDE.md`, Section 5.4).

### Troubleshooting
| Symptom / Error | Cause | Fix |
|---|---|---|
| Tenant admin only sees `Users & Companies` under **Settings** | Tenant is running an older `saas_client` build or user lacks the app's Manager group | Update/restart `saas_client` on the tenant so `_expose_module_settings_menus()` runs, and confirm the user has the app's Administrator/Manager role. |
| `You are not allowed to access 'Payment Provider' (payment.provider) records.` | Missing dynamic ACL on `payment.provider` for `base.group_erp_manager` | Pull latest `saas_client` and restart/upgrade the tenant container. |
| `You are not allowed to access 'Action Window' (ir.actions.act_window)` / `ir.actions.act_window.view` | Missing read-only ACL needed by `res.config.settings/onchange` and `cancel()` | Pull latest `saas_client` and restart/upgrade the tenant container. |
| `Access Denied` on `pos.preset`, `pos.printer`, `pos.payment.method`, `pos.note` for `support@easorar.com` | `support@easorar.com` lacked `point_of_sale.group_pos_manager` | Pull latest `saas_client` and restart/upgrade the tenant so `_ensure_easorar_support_user()` grants installed app manager groups. |
| `Security Violation: You cannot modify system or support administration groups.` | Tenant admin tried to assign `Role: Administrator` (`base.group_system`), or ran an older `saas_client` that rejected no-op `(3, group_system)` unlinks | Keep **Role** set to **`User`** for tenant users; if it occurs while saving regular roles, update `saas_client` on the tenant. |
| **"Seat limit reached"** | Active non-support internal users hit `max_internal_users` | Archive unused internal users or upgrade the plan's user limit in `/my/instances`. |
| **"Access Denied / Suspended"** | Subscription status is not `running` or `expiry_date < today` | Pay the open subscription invoice in `/my/instances`; the Master server automatically resumes the tenant. |
