# Easorar SaaS Client Bridge (`saas_client`) — End-User Guide

## 1. Overview
`saas_client` runs inside every isolated customer tenant instance. It enforces subscription seat caps, blocks access when a subscription is suspended or expired, handles single-use HMAC-SHA256 SSO logins from the Master Portal, and protects core system configuration from accidental tampering.

> **Scope:** This guide covers only the custom features added or changed by this module. For standard features and out-of-the-box options that this module does not change, use the vendor's official user documentation with the built-in help in the application.

---

## 2. User Roles & Permissions
| Role / Group | Who It Is For | Key Capabilities & Restrictions |
|---|---|---|
| **Tenant Administrator** (`base.group_erp_manager`) | Customer's ERP Admin | Manage company settings (`res.config.settings`), email servers (`ir.mail_server`), and business users within the plan's seat cap. **Cannot** install/uninstall modules, access Apps menus, edit security rules/models/groups, or modify `support@easorar.com`. |
| **Easorar Support** (`saas_client.group_easorar_support`) | Platform Support Engineers | Exclusive access to **Apps** menus, module installation/upgrades, security groups, and visibility of support accounts. Can only log in via **Support SSO**. |
| **Standard User** (`base.group_user`) | Day-to-day Tenant Staff | Normal ERP access; support accounts (`is_easorar_support=True`) are hidden from user lists. |

---

## 3. Prerequisites & Configuration (Do This First)

### 3.1 Standard Easorar Master Data
1. **Company & Email Server (`Settings → Companies` & `Settings → Technical → Outgoing Mail Servers`):** Configure tenant company details and SMTP if sending customer emails.
2. **Business Users (`Settings → Users & Companies → Users`):** Ensure at least one active non-support administrator remains enabled at all times.

### 3.2 Tenant Bridge Configuration
- `saas.client.config` is populated automatically during provisioning with `tenant_id`, `subdomain`, `master_url`, `secret_token` (or `SAAS_SSO_SECRET`), `max_internal_users`, `status`, and `expiry_date`.
- If `saas.client.config` is missing, the tenant fails closed (`status = suspended`, `max_internal_users = 0`).

---

## 4. Menu & Route Reference
| Menu Path / URL | What It Does |
|---|---|
| `/saas/auth/sso` | Public SSO endpoint validating `token`, `login`, `ts` (±60s drift), single-use `nonce`, `tenant_id`, active status/expiry, and HMAC signature before redirecting to `/web`. |
| **Apps** menus | Restricted to `saas_client.group_easorar_support` (hidden from tenant admins). |

---

## 5. Step-by-Step Workflows

### 5.1 Adding Users Within Seat Cap (`*Role: Tenant Administrator*`)
1. Open `Settings → Users & Companies → Users → New` and create an internal user (`share=False`).
   - **Expect:** Succeeds as long as active non-support internal users `< max_internal_users`. Exceeding `max_internal_users` raises a validation error.

### 5.2 SSO Login & Subscription Lockout (`*Role: Tenant User / Support*`)
1. Launch the tenant from Master Portal `/my/instances` (or `Support Login (Apps)`).
   - **Expect:** `/saas/auth/sso` verifies the single-use HMAC token and signs you in without a password prompt.
2. If the subscription expires or is suspended (`status != 'running'` or `expiry_date < today`):
   - **Expect:** Password logins and authenticated requests are blocked with `Access Denied` until the contract invoice is paid on the Master Portal.

---

## 6. Known Limits & Troubleshooting

### Known Limits
- **Support Account Password/API Keys Disabled:** `support@easorar.com` (`is_easorar_support=True`) cannot use password login, password reset, or API keys—SSO only.
- **Protected Modules:** `saas_client` and `zgil_theme` cannot be uninstalled from inside the tenant.

### Troubleshooting
- **"Seat limit reached":** Archive unused internal users or upgrade the plan's user limit in `/my/instances`.
- **"Access Denied / Suspended":** Pay the open subscription invoice in `/my/instances`; the Master server automatically resumes the tenant.
