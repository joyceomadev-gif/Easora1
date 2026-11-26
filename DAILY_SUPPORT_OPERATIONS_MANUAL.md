# Easorar SaaS Platform — Daily Support & Application Operations Manual
**Jetsoft Application Operations & Customer Success Team**  
*Target Audience: Technical Support Engineers, Application Developers, Customer Success Managers*  
*Document Version: 1.0.0 | Release: Odoo 19 Community Edition Multi-Tenant Engine*

---

## 1. Welcome & Architecture Orientation for Support Staff

As a **Jetsoft Support or Application Engineer**, your mission is to ensure smooth customer onboarding, rapid ticket resolution, instance maintenance, and seamless feature upgrades across all Easorar SaaS tenants.

### 1.1 The Golden Mental Model: Master vs. Tenant

```
┌─────────────────────────────────────────────────────────────┐
│                    SAAS MASTER CONTROL                      │
│                (https://easorar.com/easorar)                │
│                                                             │
│  - Plans, Pricing & Modules (saas.plan)                     │
│  - Customer Contracts & Subscriptions (saas.contract)       │
│  - Host Servers & Resource Allocations (saas.server)        │
│  - Tenant Instances & Provisioning Jobs (saas.tenant)       │
│  - Uses: saas_master module                                 │
└──────────────────────────────┬──────────────────────────────┘
                               │
            Auto-Provisioning / One-Click Support SSO
                               │
                               ▼
┌─────────────────────────────────────────────────────────────┐
│                 ISOLATED TENANT INSTANCE                    │
│             (https://[subdomain].easorar.com)               │
│                                                             │
│  - Customer's ERP & POS (Sales, Inventory, Invoicing)       │
│  - Dedicated Container: tenant-[subdomain]                  │
│  - Dedicated PostgreSQL DB: db_[subdomain]                  │
│  - Dedicated Unprivileged Role: usr_[hash]                  │
│  - Uses: saas_client & zgil_theme (Zero saas_master code!)  │
└─────────────────────────────────────────────────────────────┘
```

### 1.2 Core Rules Support Engineers Must Know
1. **Never install `saas_master` on a tenant instance:** The tenant Docker image (`odoo-tenant:19.0`) is deliberately stripped of control plane code. Tenants only run `saas_client` and business addons.
2. **Never hardcode hex colors in templates (`AGENTS.md`):** Easorar uses a unified design system. Always use semantic Bootstrap classes (`btn btn-primary`, `text-primary`, `bg-primary bg-opacity-10`) so branding updates propagate automatically.
3. **Database isolation is absolute:** Each tenant has an independent database and filestore. If a client instance crashes, it has zero impact on any other tenant or the master control plane.

---

## 2. Customer Onboarding Workflows

### 2.1 Workflow A: Self-Service Signup (Zero-Touch)

Most customers onboard themselves directly through the public website:

1. **Visitor Experience:**
   - Visitor navigates to `https://easorar.com` (or `http://localhost`).
   - Clicks **"Start Free Trial"** on the hero banner or clicks **"Start with [Plan]"** on the pricing grid.
   - Redirected to `/saas/signup`.
2. **Interactive Subdomain Validation:**
   - As the customer types their company name (e.g., `Acme Retail`), the form suggests `acme-retail`.
   - The form checks availability in real-time via `/saas/check_subdomain`:
     - Must be 3 – 23 alphanumeric characters and hyphens.
     - Reserved subdomains (`admin`, `api`, `portal`, `master`, `mail`, etc.) are rejected.
3. **Automated Provisioning Lifecycle:**
   - Upon form submission, the Master Odoo creates:
     - Customer Contact (`res.partner`)
     - Subscription Contract (`saas.contract`) in `state="trial"` with `end_date = today + trial_days`
     - Tenant Record (`saas.tenant`) in `state="queued"`
     - Asynchronous Job (`saas.job`)
   - The customer is redirected to an unguessable progress URL:  
     `https://easorar.com/saas/provisioning/<access_token>`
   - The provisioning worker completes in **10 – 15 seconds**.
   - Upon completion, a **"Launch My Instance"** button appears, logging the customer directly into their new ERP via Single Sign-On (SSO).

---

### 2.2 Workflow B: Assisted / Manual Onboarding (White-Glove Support)

When onboarding VIP enterprise clients or custom contracts from the back-office:

#### Step 1: Open Master Odoo
Navigate to **`https://easorar.com/easorar`** and log in with your support administrator credentials.

#### Step 2: Create Customer Contact
* Go to **Contacts > New**.
* Fill in Customer Name, Company Name, Work Email, and Phone.
* Save the record.

#### Step 3: Create the SaaS Tenant
* Go to **SaaS > Tenants > New**.
* **Tenant Name:** Customer Business Name (e.g., `Apex Logistics`).
* **Subdomain:** Unique subdomain (e.g., `apex`). The tenant URL will become `apex.easorar.com`.
* **Customer:** Select the Contact created in Step 2.
* **Subscription Plan:** Select plan (e.g., `Retail Pro Plan`).
* **Host Server:** Select an active cluster (e.g., `Local Docker Cluster`).
* **Admin Login:** Customer's email address.
* Save the tenant record.

#### Step 4: Create & Link Contract
* In the **Contract** field on the Tenant form, click **Create and Edit**.
* Set **Start Date** to today.
* Set **Trial End Date** or **Billing End Date**.
* Set **User Limit** (e.g., `10` internal users).
* Save the contract.

#### Step 5: Queue Provisioning
* Click the blue **"Queue Provisioning"** button in the top action bar.
* The tenant state changes to **`Queued`**.
* The background worker (`_cron_process_jobs`) picks up the task within seconds:
  * State transitions: `Queued` ➔ `Provisioning` ➔ `Running`.
* Once `Running`, the **Instance URL** and **Log in to Instance (SSO)** button become active!

---

## 3. Daily Tenant Operations & Support Runbook

### 3.1 One-Click Support SSO Access (Troubleshooting Client Instances)

When a customer submits a support ticket, **do not ask for their password**. Use the secure Single Sign-On bridge:

1. Open the customer's record in **SaaS > Tenants**.
2. Click the **"Log in to Instance (SSO)"** button.
3. Master Odoo generates a cryptographically signed HMAC-SHA256 handoff URL with a 60-second expiration:
   ```
   https://acme.easorar.com/saas/auth/sso?partner_id=14&ts=1732437600&nonce=...&sig=...
   ```
4. You are instantly logged in as the tenant administrator in a new browser tab.
5. Once your support session is finished, simply close the tab. The nonce is burned and cannot be replayed.

---

### 3.2 Suspending & Reactivating Customer Instances

#### Suspending for Overdue Billing:
1. Open **SaaS > Tenants** and select the tenant.
2. Click **"Suspend"**.
3. What happens in the background:
   * The Provisioning Agent immediately stops the Docker container (`docker stop tenant-<subdomain>`).
   * The database and filestore remain 100% intact.
   * If a visitor navigates to `https://<subdomain>.easorar.com`, Traefik returns a standard 502/503 service unavailable page.
   * State updates to **`Suspended`**.

#### Reactivating upon Payment:
1. Open the tenant record.
2. Click **"Resume"**.
3. What happens in the background:
   * The Agent starts the container (`docker start tenant-<subdomain>`).
   * Traefik instantly restores routing within < 2 seconds.
   * State returns to **`Running`**.

---

### 3.3 Extending Trials & Contract Renewals

When a customer upgrades or renews their subscription:

1. Open **SaaS > Contracts** and select the customer's contract.
2. Update the **End Date** (e.g., set to 1 year ahead).
3. Save the record.
4. **Automated Sync:** The Master contract model immediately pushes the new expiration date to the tenant's provisioning agent endpoint (`POST /tenants/{id}/expiry`).
5. The agent updates `saas.client.config` inside the tenant database directly.
   * *Advantage:* This sync works even if the tenant container is currently stopped or suspended!

---

### 3.4 Managing Seat Limits & License Quotas

#### How Seat Enforcement Works:
* Tenant instances have `saas_client` pre-installed.
* Whenever a tenant admin creates or activates a user (`res.users`), `saas_client` executes an atomic row lock:
  ```sql
  SELECT id FROM saas_client_config WHERE id = 1 FOR UPDATE;
  ```
* If the count of active internal users exceeds `config.max_users`, Odoo raises an explicit user-facing error:
  > *"User limit reached (X allowed). Please upgrade your subscription plan to invite more team members."*

#### Upgrading Customer User Limits:
1. Open **SaaS > Contracts** and select the customer's contract.
2. Adjust **User Limit** to the new quota (e.g., increase from 5 to 15).
3. Save the record.
4. Trigger an immediate sync by clicking **"Audit Users"** on the linked **SaaS > Tenants** record.
5. The customer can now invite additional employees immediately.

---

### 3.5 Resetting Customer Administrator Passwords

If a customer loses access to their administrator account:

#### Method A: From Master Odoo (Recommended)
1. Open **SaaS > Tenants** and click **"Log in to Instance (SSO)"**.
2. Inside the tenant instance, navigate to **Settings > Users & Companies > Users**.
3. Select the administrator user and click **Action > Change Password**.
4. Enter the temporary password requested by the client.

#### Method B: Emergency Reset via CLI
```bash
docker exec -it saas-master-db psql -U postgres -d db_<subdomain> -c "
UPDATE res_users 
SET password = 'TEMP_HASH_HERE' 
WHERE login = '<admin_email>';
"
```
*(Or use Odoo shell inside the tenant container)*:
```bash
docker exec -i tenant-<subdomain> odoo shell -d db_<subdomain> --no-http << 'EOF'
u = env['res.users'].search([('login', '=', '<admin_email>')], limit=1)
u.password = 'NewPassword123!'
env.cr.commit()
print("Password reset successfully for:", u.login)
EOF
```

---

## 4. Custom Module Development & Refinement Workflow

### 4.1 Where Addons Live in the Repository

```
odoo-client/
├── addons/
│   ├── shared/                   # Global modules shared across all tenants
│   │   ├── saas_client/          # Tenant compliance & licensing enforcement
│   │   ├── zgil_theme/           # Global branding, tokens, and framework styling
│   │   ├── saas_master/          # CONTROL PLANE ONLY (Never deployed to tenants)
│   │   └── pos_custom_addons/    # Shared retail business addons
│   │
│   └── customers/                # Dedicated customer-specific modules
│       ├── acme_custom_reports/
│       └── apex_loyalty_addon/
```

### 4.2 Local Development Mode (`DEV_MODE`) & Customer Addon Isolation

When building new features or refining existing modules:

1. In `.env`, ensure development mode is enabled:
   ```env
   DEV_MODE=true
   ```
2. **Customer Addon Isolation:** To prevent cross-customer code leakage, customer-specific addons are isolated per-tenant. When `DEV_MODE=true`, the provisioning agent checks:
   * Host `./addons/shared` ➔ Container `/opt/odoo/addons/shared` (mounted read-only)
   * Host `./addons/customers/<tenant_id>` ➔ Container `/opt/odoo/addons/customers` (mounted read-only strictly for that tenant)
3. You can edit Python and XML files directly on your host machine without rebuilding the Docker image!

---

### 4.3 Bundling New Modules into a Subscription Plan

To offer a new module (e.g., `pos_loyalty_points`) to all customers on a specific plan:

1. Place the tested module inside `addons/shared/pos_loyalty_points`.
2. Open Master Odoo at **`https://easorar.com/easorar`**.
3. Go to **SaaS > Plans** and open the target plan (e.g. `Retail Pro Plan`).
4. In the **Addons (Comma-separated)** field, append the technical name:
   ```
   point_of_sale,stock,account,pos_loyalty_points
   ```
5. Save the plan.
6. **Result for New Signups:** Any new customer subscribing to this plan will automatically have `pos_loyalty_points` installed during the 10-second provisioning process!

---

## 5. Upgrading & Migrating Live Customer Databases

When bug fixes or schema updates are released for an existing module, you must safely upgrade tenant databases.

### 5.1 Pre-Upgrade Safety Rule: The Golden Snapshot

> [!IMPORTANT]
> **Always take a database snapshot before running schema upgrades on a production customer database.**

```bash
# Snapshot tenant database in custom format
docker exec -t saas-master-db pg_dump -U postgres -d db_<subdomain> -Fc > /tmp/backup_db_<subdomain>_$(date +%Y%m%d_%H%M%S).dump
```

---

### 5.2 Upgrading a Single Tenant Instance

To upgrade a specific module (e.g. `zgil_theme` or `pos_retail`) on a single tenant:

#### Step 1: Execute Module Upgrade Command
```bash
docker exec -it tenant-<subdomain> odoo -d db_<subdomain> -u <module_name> --stop-after-init
```

#### Step 2: Restart the Tenant Container
```bash
docker restart tenant-<subdomain>
```

#### Step 3: Verify Container Logs
```bash
docker logs --tail 50 tenant-<subdomain>
```
Look for:
```
odoo.modules.loading: 1 modules successfully loaded
odoo.service.server: Evented Service running on 0.0.0.0:8069
```

---

### 5.3 Batch Upgrading All Active Tenants

When deploying a platform-wide update to a core module like `zgil_theme` or `saas_client`, use the following automated loop:

```bash
#!/usr/bin/env bash
# /opt/easorar-saas/scripts/batch_upgrade_module.sh <module_name>

MODULE_NAME=$1
if [ -z "$MODULE_NAME" ]; then
    echo "Usage: ./batch_upgrade_module.sh <module_name>"
    exit 1
fi

echo "=========================================================="
echo "Starting Platform-Wide Upgrade for Module: $MODULE_NAME"
echo "=========================================================="

CONTAINERS=$(docker ps --filter "name=tenant-" --format "{{.Names}}")

for CONTAINER in $CONTAINERS; do
    SUBDOMAIN=${CONTAINER#tenant-}
    DB_NAME="db_${SUBDOMAIN}"
    echo ""
    echo ">>> Upgrading $CONTAINER (Database: $DB_NAME)..."
    
    # 1. Take snapshot
    docker exec -t saas-master-db pg_dump -U postgres -d "$DB_NAME" -Fc > "/tmp/preupgrade_${DB_NAME}.dump"
    
    # 2. Run Odoo upgrade
    if docker exec -t "$CONTAINER" odoo -d "$DB_NAME" -u "$MODULE_NAME" --stop-after-init; then
        echo ">>> Upgrade successful. Restarting container..."
        docker restart "$CONTAINER"
    else
        echo "!!! ERROR upgrading $CONTAINER. Check logs immediately."
    fi
done

echo ""
echo "=========================================================="
echo "Platform-wide upgrade finished."
echo "=========================================================="
```

---

### 5.4 Rollback Runbook (If Migration Fails)

If a schema upgrade causes an unhandled error:

```bash
# 1. Stop tenant container
docker stop tenant-<subdomain>

# 2. Restore pre-upgrade database snapshot
docker exec -i saas-master-db pg_restore -U postgres -d db_<subdomain> --clean --if-exists < /tmp/preupgrade_db_<subdomain>.dump

# 3. Start tenant container
docker start tenant-<subdomain>

# 4. Verify healthy state
docker logs --tail 30 tenant-<subdomain>
```

---

## 6. Support Troubleshooting Playbooks

### Problem 1: Customer Reports "Cannot Connect / 502 Bad Gateway"
* **Check 1:** Is the container running?
  ```bash
  docker ps --filter "name=tenant-<subdomain>"
  ```
  If status is `Exited`, inspect crash logs:
  ```bash
  docker logs --tail 100 tenant-<subdomain>
  ```
* **Check 2:** Did the customer run out of memory?
  ```bash
  docker inspect tenant-<subdomain> --format '{{.State.OOMKilled}}'
  ```
  If `true`, upgrade the tenant's memory quota on the host server or in Master Odoo.

### Problem 2: Customer Cannot Log In ("Access Denied")
* **Check 1:** Has the contract expired?
  * Look up the contract in **SaaS > Contracts**. If `end_date` is in the past, `saas_client` automatically denies login to all users. Update `end_date` to restore access.
* **Check 2:** Is the tenant state `suspended`?
  * Click **"Resume"** on the tenant record.

### Problem 3: Subdomain Rename Request
If a customer changes their business name from `abc` to `xyz`:
1. Stop and remove the old container:
   ```bash
   docker stop tenant-abc && docker rm tenant-abc
   ```
2. Rename the database:
   ```bash
   docker exec -it saas-master-db psql -U postgres -c "ALTER DATABASE db_abc RENAME TO db_xyz;"
   ```
3. Update the tenant record in Master Odoo: change `subdomain` to `xyz`.
4. Trigger container recreation from Master Odoo.
5. Traefik automatically routes `https://xyz.easorar.com` to the renamed instance!
