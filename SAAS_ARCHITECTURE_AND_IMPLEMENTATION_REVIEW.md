# Easorar SaaS Platform — Comprehensive Architecture & Implementation Review

**Platform:** Easorar SaaS Multi-Tenant Platform (Odoo 19 Community Edition)  
**Author / Engineering:** Jetsoft  
**Review Status:** Fully Verified Live on Docker Stack  
**Verification Target:** External Tool & Security Audit Review  

---

## 1. Executive Summary

The **Easorar SaaS Platform** is a secure, automated, multi-tenant enterprise resource planning (ERP) platform built on top of **Odoo 19 Community Edition**, **Docker**, **PostgreSQL 16**, and **Traefik v3**.

It enables a single platform owner to offer self-service, turnkey Odoo ERP deployments on isolated subdomains (`<subdomain>.easorar.com` or `<subdomain>.localhost`). Each customer receives a **dedicated Docker container**, an **isolated PostgreSQL database**, a **scoped unprivileged database role**, and **dedicated filestore storage**, provisioned in **~10–12 seconds** via template database cloning.

The platform architecture enforces strict zero-trust isolation:
- Tenant containers operate in a network perimeter isolated from the control plane.
- Control-plane code (`saas_master`) is physically excluded from customer tenant images.
- Database access from tenant containers is governed by subnet-level regex allowlists.
- Customer administrators are prevented from modifying license limits, contract status, or seat quotas through database ACLs, model locks, and out-of-band audit mechanisms.

---

## 2. System Architecture & Topology

```text
                                  [ Public Web Traffic (HTTP 80 / HTTPS 443) ]
                                                       │
                                                       ▼
 ┌───────────────────────────────────────────────────────────────────────────────────────────────────────────┐
 │                                         Traefik v3 Reverse Proxy                                          │
 │  - Attached to saas_control_net & saas_tenant_net                                                         │
 │  - Dynamic Docker container discovery via labels                                                          │
 │  - Host routing: (localhost || app.localhost) -> Master Odoo                                              │
 │  - Subdomain routing: *.localhost -> Tenant Containers                                                    │
 │  - L7 Client IP Filter: Blocks saas_tenant_net (172.21.0.0/16) from accessing master routes (HTTP 404)     │
 └───────────────────────────────────┬───────────────────────────────────┬───────────────────────────────────┘
                                     │                                   │
              ┌──────────────────────┘                                   └──────────────────────┐
              │                                                                                 │
              ▼ [saas_control_net: 172.24.0.0/16]                             [saas_tenant_net: 172.21.0.0/16] ▼
 ┌─────────────────────────┐                                                    ┌─────────────────────────┐
 │       Master Odoo       │                                                    │    Tenant Containers    │
 │  - Image: odoo-client   │                                                    │  - Image: odoo-tenant   │
 │  - Module: saas_master  │                                                    │  - Zero control plane   │
 │  - Subscriptions, plans │                                                    │  - Module: saas_client  │
 │  - Async job queue cron │                                                    │  - Custom filestore vol │
 │  - Customer Portal UI   │                                                    │  - Seat limit & lockout │
 └────────────┬────────────┘                                                    └────────────┬────────────┘
              │                                                                              │
              │ (HMAC-SHA256 Auth)                                                           │ (usr_<hash> role only)
              ▼                                                                              ▼
 ┌─────────────────────────┐                                                    ┌─────────────────────────┐
 │   Provisioning Agent    │                                                    │  PostgreSQL 16 Cluster  │
 │  - FastAPI Microservice │─────── Docker Socket (/var/run/docker.sock) ──────►│  - HBA Regex Allowlist  │
 │  - Bound to 127.0.0.1   │                                                    │  - odoo_template_base   │
 │  - Clones DBs & volumes │─────── Superuser Connection (postgres) ───────────►│  - odoo_template_retail │
 │  - Nonce Replay Cache   │                                                    │  - saas_master_db       │
 └─────────────────────────┘                                                    │  - tenant_<id> DBs      │
                                                                                └─────────────────────────┘
```

### 2.1 Network Segmentation & IPAM Pinning

The system operates across two physically separate bridge networks with statically pinned IPAM subnets defined in `docker-compose.yml`:

1. **`saas_control_net` (`172.24.0.0/16`):**
   - Connects `saas-master-odoo`, `saas-agent`, `saas-master-db`, and `saas-traefik`.
   - Host to the provisioning agent API (port `8000`), which is bound strictly to `127.0.0.1` and unreachable by tenant containers.
2. **`saas_tenant_net` (`172.21.0.0/16`):**
   - Connects customer tenant containers (`tenant-*`), `saas-master-db`, and `saas-traefik`.
   - Customer containers have zero routing to `saas-master-odoo` or `saas-agent`.
   - Traefik applies an L7 Client IP middleware:
     ```yaml
     rule: (Host(`localhost`) || Host(`app.localhost`)) && !ClientIP(`${TENANT_SUBNET:-172.21.0.0/16}`)
     ```
     Any HTTP request originating from a tenant container targeting the master backend returns **HTTP 404**.

### 2.2 Domain Architecture & Migration Strategy (Localhost to Production)

The platform is designed around dynamic wildcard subdomain routing. `localhost` is strictly a development and pre-launch convenience, fully abstracted from the application code:

1. **Current Local Development Setup:**
   - **Base Domain Parameter:** Managed via system parameter `saas.base_domain` in Odoo Master and `BASE_DOMAIN` environment variable in the agent/docker-compose stack (defaults to `localhost`).
   - **Tenant Routing:** Every tenant container is labeled with `traefik.http.routers.<name>.rule=Host('<subdomain>.localhost')`.
   - **Zero Hosts-File Modification:** Standard modern browsers (Chrome, Edge, Firefox, Safari) and HTTP clients automatically resolve `*.localhost` loopback domains to `127.0.0.1` per RFC 6761, providing instant multi-tenant testing out of the box.

2. **Production Domain Migration Runbook (e.g. `easorar.com`):**
   - **Step 1: DNS Setup:** Configure Wildcard DNS on your domain registrar or Cloudflare:
     - `A` record: `easorar.com` ➔ `<HOST_PUBLIC_IP>`
     - `A` record (Wildcard): `*.easorar.com` ➔ `<HOST_PUBLIC_IP>`
   - **Step 2: Environment Configuration:** Update `.env`:
     ```env
     BASE_DOMAIN=easorar.com
     ```
   - **Step 3: Master Configuration:** In Odoo Master backend (`Settings > Technical > Parameters > System Parameters`), update:
     - `saas.base_domain` = `easorar.com`
     - `web.base.url` = `https://easorar.com`
   - **Step 4: Production Wildcard TLS Activation (Phase 6 Roadmap):**
     - The local development stack runs on HTTP port 80. For production SSL, Traefik v3 DNS-01 ACME challenge configuration is fully documented in `DEPLOYMENT_OPERATIONS_MANUAL.md` and `DEPLOYMENT_GUIDE.md` to automatically issue wildcard certificates (`*.easorar.com`) via Cloudflare / DNS provider API.
   - **Step 5: Zero-Downtime Tenant Transition:**
     - All newly created tenants automatically receive `https://<subdomain>.easorar.com`.
     - Existing running tenants update their Traefik labels dynamically on container recreation or agent sync.

---

## 3. Core Component Implementation

### 3.1 Master Control Center (`addons/shared/saas_master`)

The master application orchestrates subscription billing, plan bundles, and container lifecycle events.

- **`saas.server`:** Tracks available host servers running the provisioning agent. Communicates via canonical HMAC-SHA256 signed REST requests. Overrides stored secrets with environment variable `AGENT_SECRET` for local servers to enable zero-downtime rotation.
- **`saas.plan`:** Defines subscription tiers, trial periods, user seat limits (`max_users`), bundled modules, and baseline template database (`odoo_template_base` or `odoo_template_retail`).
- **`saas.tenant`:** Represents a customer instance. Enforces subdomain format (`^[a-z0-9][a-z0-9-]{1,21}[a-z0-9]$`) and reserved keyword exclusion. Tracks instance state: `draft` ➔ `queued` ➔ `provisioning` ➔ `running` ➔ `suspended` ➔ `deleted`. Contains methods for provisioning, suspension, resumption, deletion, single-use SSO generation, and out-of-band user quota auditing.
- **`saas.contract`:** Links a customer partner to a plan and tenant instance. Houses contract start/end dates and automated renewal hooks. Editing `end_date` synchronizes directly with the agent's dedicated `/expiry` endpoint without starting suspended instances. Guards against double-renewal by checking `saas_settled` before advancing end dates. Cascades contract deletion when a tenant is unlinked.
- **`saas.job`:** Asynchronous transactional job queue. Background worker cron (`_cron_process_jobs`) picks up pending jobs, calls the provisioning agent, transitions tenant states, and automatically scrubs customer `admin_password` from `payload` to `"[REDACTED]"` upon completion. Passwords are pre-hashed with PBKDF2 upon queueing so plaintext passwords never touch the database. Includes automated reaper logic for jobs stuck in `running` > 30 minutes (which also sanitizes payloads on timeout), and restricts `action_retry` to `status == 'failed'`.
- **Controllers & Customer Journey:**
  - `landing_templates.xml` / `onboarding.py`:
    - Public marketing homepage (`/`) serving hero value propositions, POS / Inventory / Accounting capability showcases, and dynamic pricing tiers from active `saas.plan` records.
    - Smart visitor routing: Public users see the landing page; authenticated portal users are redirected to `/my/instances`; internal admins are redirected to `/easorar`.
    - Prominent "Start Free Trial" CTA routes directly to `/saas/signup` (with optional `?plan_id=<id>` pre-selection from pricing cards).
    - Public signup (`/saas/signup`): collects company name, contact email, password, desired subdomain, and subscription plan.
    - Real-time client-side / JSON-RPC subdomain availability checker (`/saas/check_subdomain`).
    - Transactional partner creation, server allocation, tenant creation, and contract creation with `trial_days` expiration.
    - Unguessable tokenized progress polling (`/saas/provisioning/<access_token>`) displaying live provisioning animation and instant SSO redirect once container startup succeeds.
  - `portal.py`: Customer portal (`/my/instances`, `/my/instances/<id>`) allowing authorized customers to monitor status and launch one-click SSO sessions.

### 3.2 Tenant Bridge Module (`addons/shared/saas_client`)

Pre-installed in all tenant template databases. Enforces compliance from within the tenant environment:

- **Strict Access Control & Fail-Closed State (`models/saas_client_config.py`):** Revokes `create`, `write`, and `unlink` permissions on `saas.client.config` for `base.group_system` (`1,0,0,0`). If the configuration record is deleted or tampered with, `get_config()` fails closed by generating a locked configuration (`max_internal_users=0, status='suspended'`).
- **Master-Authoritative Telemetry & Enforcement:** Because tenant databases are writable by tenant database owners, the Master platform treats internal tenant configuration as cached operational hints rather than absolute enforcement. The true enforcement authority is the Master SaaS audit loop (`action_audit_users` / `/audit-users`), which compares out-of-band user counts to the contract seat cap and automatically suspends violating containers.
- **Seat Limit Enforcement (`models/res_users.py`):** Hooks into `res.users.create` and `res.users.write`. Acquires an atomic row-level lock (`SELECT id FROM saas_client_config WHERE id = %s FOR UPDATE;`) to serialize concurrent creations, counts active non-share internal users, and aborts with `UserError` if the plan quota is exceeded.
- **Contract Lockout (`models/res_users.py`):** Hooks into `_check_credentials`. Denies login (`AccessDenied`) to all users (including UID 2 admin) if `config.status != 'running'` or `config.expiry_date < today`.
- **Anti-Tampering (`models/ir_module_module.py`):** Overrides `button_immediate_uninstall` and `button_uninstall` to raise `UserError` if any administrator attempts to uninstall `saas_client` or `zgil_theme`.
- **Out-of-Database HMAC SSO (`controllers/sso.py`):** Authenticates handoff links from master portal. The shared SSO secret is injected dynamically via container environment variable (`SAAS_SSO_SECRET`) and never stored in the database. Validates HMAC signature, timestamp drift (max 60 seconds), tenant ID binding, and single-use nonce consumption.

### 3.3 Provisioning Agent (`zgil-platform`)

An independent FastAPI microservice running on Python 3.12:

- **Canonical HMAC-SHA256 Verification (`auth.py`):** Every request must supply `X-Signature`, `X-Timestamp`, and `X-Nonce`. Validates canonical string `METHOD:PATH:TIMESTAMP:NONCE:BODY_HASH` against the shared secret.
- **Persistent Nonce Replay Protection:** Replay nonces are stored in SQLite (`/var/lib/odoo/backups/nonces.sqlite`) on persistent storage, surviving container restarts. Automatically purges expired nonces using a sliding TTL window.
- **Database Service (`db_service.py`):**
  - Instant cloning via PostgreSQL `CREATE DATABASE <target> WITH TEMPLATE <template>;`.
  - Generates dedicated PostgreSQL roles (`usr_<hash>`) with `NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT CONNECTION LIMIT 25` and random 32-character hex passwords.
  - Strict ownership scoping: iterates over tables, sequences, and views in `public` schema executing `ALTER ... OWNER TO usr_<hash>`, eliminating cluster-wide reassignment risks.
  - Revokes `CONNECT` from `PUBLIC` on all tenant databases.
  - Completely excludes the master `odoo` user from connecting to or querying tenant databases.
  - Atomic seeding of `saas_client_config` and PBKDF2-SHA512 hashing of the tenant administrator password.
- **Docker Service (`docker_service.py`):**
  - Spawns tenant containers on `saas_tenant_net` with Traefik reverse-proxy labels.
  - Enforces container hardening: drops all Linux capabilities (`cap_drop=['ALL']`), enables only minimal capabilities (`CHOWN`, `SETUID`, `SETGID`, `DAC_OVERRIDE`), enforces `no-new-privileges:true`, sets `pids_limit=200`, and caps memory (`512MB`) and CPU (`0.5 cores`).
  - Clones filestore directories into dedicated named Docker volumes (`odoo-tenant-<id>-filestore`).
- **REST Endpoints:**
  - `GET /health`: Healthcheck endpoint verifying PostgreSQL and Docker daemon connectivity.
  - `POST /tenants`: Provisions a new tenant. Includes 409 Conflict safety guard blocking execution if the database or container already exists (unless `force_recreate=true`). Full rollback cleanup drops database and role if seeding or container startup fails.
  - `POST /tenants/{id}/suspend`: Stops the tenant container and pushes `status='suspended'` to the tenant database.
  - `POST /tenants/{id}/resume`: Restarts the tenant container, resets status to `running`, and syncs contract expiry dates.
  - `POST /tenants/{id}/expiry`: Dedicated endpoint that updates `saas_client_config.expiry_date` via out-of-band SQL without starting suspended containers.
  - `GET /tenants/{id}/audit-users`: Authoritative out-of-band SQL query counting active non-share internal users directly in the tenant database.
  - `DELETE /tenants/{id}`: Completely tears down the container, drops the PostgreSQL database, drops the isolated role, and deletes the filestore volume.

### 3.4 Dedicated Tenant Docker Image (`odoo-tenant:19.0`)

Built from `docker/Dockerfile.tenant`:
- Zero control-plane code: copies exclusively `addons/shared/saas_client`, `addons/shared/zgil_theme`, and `addons/third_party`.
- Zero cross-customer addon exposure: `addons/customers` is NOT baked into the image; tenant-specific customer modules are mounted dynamically per-tenant at runtime only if configured.
- Does not contain `addons/shared/saas_master` or any control-plane models.
- Includes custom `docker/wait-for-psql.py` ensuring PostgreSQL is accepting connections for the specific tenant database and user role before executing `odoo`.

---

## 4. Security Architecture & Threat Mitigations

```mermaid
flowchart TD
    subgraph ClientPerimeter["Client Perimeter (saas_tenant_net)"]
        TC["Tenant Container (odoo-tenant:19.0)"]
    end

    subgraph ProxyEdge["Edge Proxy"]
        TR["Traefik v3 Proxy"]
    end

    subgraph ControlPerimeter["Control Perimeter (saas_control_net)"]
        MO["Master Odoo (saas_master)"]
        PA["Provisioning Agent (FastAPI)"]
    end

    subgraph DataStorage["PostgreSQL 16 Cluster"]
        PG["PostgreSQL Server"]
        HBA{"pg_hba.conf Allowlist"}
        TDB[("Tenant DB (tenant_*)")]
        MDB[("Master DB (saas_master_db)")]
    end

    TC -- "1. Probe Master Route" --> TR
    TR -- "ClientIP: 172.21.0.0/16" --> BL1["HTTP 404 Blocked"]
    
    TC -- "2. Superuser psql Connect" --> PG
    PG --> HBA
    HBA -- "Role != /^usr_/" --> BL2["FATAL: pg_hba.conf rejects"]
    HBA -- "Role == /^usr_/" --> TDB
    
    MO -- "3. HMAC REST Call" --> PA
    PA -- "Clones Template" --> TDB
```

| Threat Vector | Severity | Vulnerability Description | Applied Mitigation & Technical Verification |
|---|---|---|---|
| **L7 Control-Plane Bridge Crossing** | Critical | Tenant containers resolving master hostnames via Traefik. | Added Traefik middleware `!ClientIP('172.21.0.0/16')` on master router. Defense-in-depth on Linux hosts where container remote IPs are preserved. |
| **PostgreSQL Superuser Compromise** | Critical | Tenant container connecting as `postgres` or `odoo` across shared network. | Implemented regex allowlist in `pg_hba.conf`: `host all /^usr_ 172.21.0.0/16 scram-sha-256` followed by `host all all 172.21.0.0/16 reject`. Superuser connections rejected with **FATAL**. Revoked `CONNECT` on `template1` from `PUBLIC`. |
| **Master Role Privilege Creep** | Critical | Master `odoo` user possessing access to all tenant databases. | Stripped `GRANT CONNECT ... TO odoo` and table privileges on tenant DBs in `db_service.py`. Tenant DBs only accept `usr_<hash>` and `postgres`. |
| **Tenant License / Quota Tampering** | Critical | Tenant admin altering seat caps or status via direct SQL or ORM. | Revoked `write`, `create`, `unlink` in `ir.model.access.csv` (`1,0,0,0`). `get_config()` fails closed if row is deleted. Master platform out-of-band audit loop (`action_audit_users`) acts as ultimate authority and suspends violating containers. |
| **Cross-Customer Addon Exposure** | High | Every tenant shipping other customers' custom addons. | Removed `addons/customers` from base tenant image; `docker_service.py` dynamically mounts only the tenant's dedicated customer directory at runtime. |
| **SSO Secret Database Exposure** | High | Tenant admin reading SSO secret from `saas.client.config`. | Moved secret out-of-database into container environment variable (`SAAS_SSO_SECRET`); `saas_client_config.secret_token` is left empty in the database. |
| **User Cap Race Condition** | High | Concurrent `res.users` creations bypassing limit under `NOWAIT`. | Replaced with atomic blocking `SELECT ... FOR UPDATE;` on `saas_client_config` row, serializing user creations. |
| **Unintended Container Resumption** | High | Contract renewal starting suspended instances. | Built dedicated `POST /tenants/{id}/expiry` agent endpoint; updated `saas.contract.write` to update expiry date without altering container status. Added `saas_settled` invoice guard against double-renewal. |
| **Accidental Data Overwrite** | High | Re-provisioning an active or suspended tenant dropping existing data. | Added 409 Conflict safety guard checking database and container existence before executing drops. |
| **Credential Persistence in UI/Backups** | High | Customer admin passwords stored in plaintext in `saas.job.payload`. | Pre-hashed with PBKDF2 upon queueing so plaintext passwords never touch the database; sanitized to `"[REDACTED]"` upon job completion, timeout reaper, or failure. |
| **HMAC Replay Attacks** | High | Re-submitting intercepted agent API requests. | SQLite-backed nonce replay table (`nonces.sqlite`) with 300s timestamp drift and persistent TTL purge. |
| **Module Uninstall Tampering** | Medium | Tenant admin attempting to remove SaaS limits or theme. | Overrode `ir.module.module` uninstallation buttons to raise `UserError` on `saas_client` and `zgil_theme`. |
| **Container Breakout / Privilege Escalation** | Medium | Compromised Odoo process gaining host privileges. | Dropped all Linux capabilities (`cap_drop=['ALL']`), added `no-new-privileges:true`, capped PIDs to 200, and enforced memory/CPU limits. |

---

## 5. End-to-End Operational Lifecycle

### 5.1 Onboarding & Automated Provisioning
1. Customer visits `http://localhost/saas/signup`.
2. Real-time AJAX requests to `/saas/check_subdomain` validate format, length, and uniqueness against `saas.tenant`.
3. Upon form submission, master Odoo creates partner, `saas.tenant` (`state='queued'`), `saas.contract` (`state='trial'`), and enqueues a `saas.job` (`action='create'`).
4. Browser redirects to `/saas/provisioning/<access_token>` with tokenized polling.
5. Asynchronous worker cron (`_cron_process_jobs`) executes:
   - Signs canonical HMAC request and calls `POST /tenants` on `saas-agent`.
   - Agent terminates connections and clones `odoo_template_base` in ~10 seconds.
   - Generates isolated `usr_<hash>` role and reassigns `public` schema ownership.
   - Injects tenant configuration and hashes admin password.
   - Spawns hardened `odoo-tenant:19.0` container attached to `saas_tenant_net`.
   - Attaches Traefik labels for `<subdomain>.localhost`.
   - Scrubs admin password in `saas.job.payload` to `"[REDACTED]"`.
6. Progress polling detects `state='running'` and redirects customer to `http://<subdomain>.localhost`.

### 5.2 Single-Sign-On (SSO) Authentication
1. Customer clicks **One-Click SSO Login** in portal or master admin.
2. Master validates requesting identity and generates single-use HMAC token incorporating `tenant_id`, `admin_login`, timestamp, and single-use nonce.
3. User browser navigates to `http://<subdomain>.localhost/saas/auth/sso?token=...`.
4. Tenant bridge controller (`sso.py`) verifies signature and single-use nonce, authenticates the session, and issues a 303 Redirect to `/web`.

### 5.3 Subscription Suspension & Expiry
1. Daily subscription cron (`_cron_process_subscriptions`) inspects `saas.contract` records.
2. For expired trials or unpaid subscriptions, triggers `tenant.action_suspend()`.
3. Agent shuts down tenant container and sets `status='suspended'` in `saas_client_config`.
4. Master blocks SSO generation. Any direct login attempts via web return `AccessDenied: Instance Lockout`.

### 5.4 Resumption & Contract Renewal
1. Operator or customer renews subscription in master.
2. Master updates contract `end_date` and calls agent `/expiry` endpoint.
3. Master executes `action_resume()`; agent starts container and flips status to `running`.
4. Web traffic routes immediately (`HTTP 200`).

### 5.5 Teardown & Purge
1. Operator triggers `action_delete()` in master.
2. Agent stops and removes Docker container, drops PostgreSQL database, drops isolated role, and deletes Docker filestore volume.
3. Tenant record transitions to `state='deleted'`. Unlinking the tenant cascades cleanly to associated contracts without leaving orphan records.

---

## 6. Live Empirical Test Verification

The integration verification suite (`scripts/test_e2e_provisioning.py`) tests the entire multi-tenant lifecycle against the live running stack:

```text
============================================================
STARTING FULL END-TO-END SAAS VERIFICATION
============================================================
[OK] Server found: ID=1, Name=Primary Local Docker Host, URL=http://saas-agent:8000
[OK] Plan found: ID=3, Name=Standard Business ERP, Modules=zgil_theme, Max Users=10

--- Step 1: Enqueue Tenant Provisioning ---
[OK] Tenant created: ID=40, TenantID=tenant-acmetest, State=draft
[OK] Provision queued: State=queued
[OK] Job enqueued: ID=37, Status=pending, Attempts=0

--- Step 2: Executing Background Provisioning Worker ---
[OK] Worker finished in 10.90s
Job Status: done, Last Error: False
Tenant State: running, URL: http://acmetest.localhost, DB: tenant_acmetest, Container: fe02cc27c724...

--- Step 3: Verifying Tenant Database Configuration ---
[OK] PostgreSQL database 'tenant_acmetest' exists.
[OK] Verified saas.client.config ACL is read-only for tenant admin: (True, False, False, False)

--- Step 4: Testing HTTP Routing & Single-Sign-On (SSO) ---
[OK] Traefik HTTP routing to tenant /web/login: status=200
[OK] Generated SSO URL: http://acmetest.localhost/saas/auth/sso?token=...
[OK] SSO Login Response: status=303, Location=/web
[OK] Out-of-band user audit verified: 1 active internal user(s) confirmed.

--- Step 4b: Testing Customer Portal Access Rights ---
[OK] Customer Portal User successfully queried saas.tenant records: found 1
[OK] Customer Portal User successfully queried saas.contract records: found 1
[OK] Customer Portal User read allowed tenant fields: Acme Test Corp, URL=http://acmetest.localhost
[OK] Confirmed: Field-level security strictly blocks portal user from reading sso_secret and access_token (AccessError raised).
[OK] Confirmed: Customer admin_password was properly scrubbed/redacted from saas.job.payload.

--- Step 4c: Testing Contract Expiry Date Sync ---
[OK] contract.write() returned boolean True.
[OK] Confirmed: Tenant database saas_client_config.expiry_date correctly updated to 2026-12-23.

--- Step 4d: Testing 409 Conflict Guard against Existing Tenant ---
[OK] 409 Conflict correctly raised by agent when attempting to overwrite existing tenant: 409

--- Step 5: Testing Tenant Suspension & Lockout ---
[OK] Tenant State after suspend: suspended
[OK] Master correctly blocked SSO token generation for suspended tenant.
[OK] Tenant database status verified in saas_client_config: suspended

--- Step 6: Testing Tenant Resumption ---
[OK] Tenant State after resume: running
[OK] Tenant database status verified in saas_client_config after resume: running
[OK] Traefik HTTP routing to resumed tenant /web/login: status=200

--- Step 7: Testing Tenant Teardown & Role Cleanup ---
[OK] Tenant State after delete: deleted
[OK] Database 'tenant_acmetest' dropped from PostgreSQL: True

============================================================
ALL END-TO-END SAAS VERIFICATION TESTS PASSED SUCCESSFULLY!
============================================================
```

### Live Security Probes
```bash
# Probe 1: Direct Master route inspection from tenant perimeter
docker run --rm --network saas_tenant_net curlimages/curl:latest -s -o /dev/null -w "%{http_code}\n" http://saas-traefik/web/login -H "Host: localhost"
# Result: 404 Not Found (Blocked by Traefik L7 IP Filter)

# Probe 2: Superuser database connection from tenant perimeter
docker run --rm --network saas_tenant_net -e PGPASSWORD=odoo postgres:16 psql -h db -U postgres -d postgres -tAc "select 1"
# Result: FATAL: pg_hba.conf rejects connection for host "172.21.0.4", user "postgres"

# Probe 3: Master odoo role database connection from tenant perimeter
docker run --rm --network saas_tenant_net -e PGPASSWORD=odoo postgres:16 psql -h db -U odoo -d postgres -tAc "select 1"
# Result: FATAL: pg_hba.conf rejects connection for host "172.21.0.4", user "odoo"

# Probe 4: Scoped tenant role password authentication from tenant perimeter
docker run --rm --network saas_tenant_net -e PGPASSWORD=probe_pass postgres:16 psql -h db -U usr_probe -d postgres -tAc "select 1"
# Result: Connection accepted into password verification (Matches regex allowlist /^usr_)
```

---

## 7. Project File & Directory Map

```text
odoo-client/
├── addons/
│   ├── shared/
│   │   ├── saas_master/                 # Master control plane module
│   │   │   ├── controllers/             # Onboarding & customer portal
│   │   │   ├── data/                    # Bootstrap server/plans & cron jobs
│   │   │   ├── models/                  # Server, Plan, Tenant, Contract, Job models
│   │   │   ├── security/                # Access control & record rules
│   │   │   └── views/                   # Menus, forms, lists & website templates
│   │   ├── saas_client/                 # Hardened tenant bridge module
│   │   │   ├── controllers/             # Single-use HMAC SSO endpoint
│   │   │   ├── models/                  # User quota locking, credential lockout, anti-tamper
│   │   │   └── security/                # Read-only ACL (1,0,0,0) for saas.client.config
│   │   └── zgil_theme/                  # Easorar theme design system & tokens
│   ├── third_party/                     # Bundled accounting & reporting addons
│   └── customers/                       # Customer-specific addons mount
├── docker/
│   ├── Dockerfile                       # Master Odoo image (odoo-client:latest)
│   ├── Dockerfile.tenant                # Zero control-plane tenant image (odoo-tenant:19.0)
│   ├── odoo.conf                        # Base Odoo server configuration
│   ├── wait-for-psql.py                 # Tenant DB readiness & credential targeter
│   ├── init/
│   │   ├── 01-create-odoo-role.sh       # Master odoo role setup (NOCREATEDB)
│   │   └── 02-hba-hardening.sh          # Idempotent pg_hba.conf regex allowlist configurator
│   └── traefik/
│       └── traefik.yml                  # Traefik v3 proxy entrypoints & providers
├── scripts/
│   ├── seed_template_db.py              # Template database seeder (base & retail)
│   ├── test_e2e_provisioning.py         # Full live end-to-end integration test suite
│   └── test_tenant_routing_sso.py       # Standalone routing and SSO test script
├── zgil-platform/                       # Provisioning Agent microservice (FastAPI)
│   ├── Dockerfile                       # Agent container build file
│   ├── requirements.txt                 # FastAPI, Docker SDK, psycopg2, cryptography
│   └── app/
│       ├── auth.py                      # Canonical HMAC-SHA256 signature verification
│       ├── config.py                    # Environment settings & validation
│       ├── db_service.py                # Database cloner, role generator, ownership reassigner
│       ├── docker_service.py            # Container lifecycle, hardening limits, filestore volume cloner
│       ├── main.py                      # REST route controllers & error rollback handlers
│       └── schemas.py                   # Pydantic request & response models
├── docker-compose.yml                   # Multi-service stack & pinned IPAM network definitions
├── DEPLOYMENT_GUIDE.md                  # Production DNS, Traefik SSL/ACME & server runbook
└── README.md                            # Architecture overview & developer quickstart
```

---

## 8. Implementation Status Matrix

| Component | Feature / Capability | Implementation State | Verification Evidence |
|---|---|:---:|---|
| **Reverse Proxy** | Dynamic Docker Subdomain Routing | 🟢 Complete | Traefik routes `<subdomain>.localhost` dynamically. |
| **Reverse Proxy** | Cross-Network L7 Isolation | 🟢 Complete | `!ClientIP('172.21.0.0/16')` returns HTTP 404 for tenant traffic. |
| **Control Plane** | Multi-Server & Plan Management | 🟢 Complete | `saas.server` and `saas.plan` bootstrap models operational. |
| **Control Plane** | Asynchronous Job Queue & Cron | 🟢 Complete | `saas.job` worker cron processes enqueued tasks in background. |
| **Control Plane** | Credential Redaction | 🟢 Complete | `admin_password` scrubbed to `[REDACTED]` after provisioning. |
| **Control Plane** | Stuck Job Reaper Cron | 🟢 Complete | Automatically fails orphaned jobs running > 30 minutes. |
| **Control Plane** | Out-of-Band User Quota Audit | 🟢 Complete | `action_audit_users()` queries agent and posts count to chatter. |
| **Provisioning Agent** | Rapid DB Template Cloning | 🟢 Complete | Instant cloning from template database (~10.9s). |
| **Provisioning Agent** | Role Scoping & Ownership Transfer | 🟢 Complete | Tables/sequences/views in `public` assigned strictly to `usr_<hash>`. |
| **Provisioning Agent** | Master Role Disconnection | 🟢 Complete | `odoo` role denied CONNECT and table grants on tenant databases. |
| **Provisioning Agent** | Container Hardening Limits | 🟢 Complete | `cap_drop=['ALL']`, `no-new-privileges`, `pids_limit=200`, memory/CPU caps. |
| **Provisioning Agent** | Persistent Nonce Replay Guard | 🟢 Complete | SQLite database (`nonces.sqlite`) with sliding TTL expiration. |
| **Provisioning Agent** | Dedicated Expiry Sync Endpoint | 🟢 Complete | `POST /expiry` updates DB without starting suspended containers. |
| **Provisioning Agent** | 409 Conflict Safety Guard | 🟢 Complete | Prevents overwriting active or suspended tenants without force flag. |
| **Tenant Bridge** | Model Access Rights Lockout | 🟢 Complete | `saas.client.config` ACL strictly read-only (`1,0,0,0`) for tenant admin. |
| **Tenant Bridge** | Atomic Seat-Cap Enforcement | 🟢 Complete | `SELECT ... FOR UPDATE;` prevents concurrent quota bypass. |
| **Tenant Bridge** | Single-Use HMAC SSO Handoff | 🟢 Complete | Single-use nonce, 60s expiration, redirects to `/web` (HTTP 303). |
| **Tenant Bridge** | Anti-Tamper Protection | 🟢 Complete | Uninstall buttons disabled for `saas_client` and `zgil_theme`. |
| **Operations** | Dual Template Seeder | 🟢 Complete | Seeds `odoo_template_base` and `odoo_template_retail` (`datallowconn=f`). |
| **Operations** | Automated Integration Test Suite | 🟢 Complete | `scripts/test_e2e_provisioning.py` verifies full 7-step lifecycle. |
| **Roadmap** | E-Commerce Storefront & Payment Gateways | 🟡 Roadmap (Phase 3) | Self-service trial signup active; checkout & card payments scheduled. |
| **Roadmap** | Automated Recurring Invoicing Cron | 🟡 Roadmap (Phase 5) | Subscription expiration active; automated invoicing scheduled. |
| **Roadmap** | Scheduled S3 Backups & Restore UI | 🟡 Roadmap (Phase 6) | Sync `/backup` endpoint active; scheduled S3 cron & restore scheduled. |
| **Roadmap** | Automated ACME TLS Wildcard Certificates | 🟡 Roadmap (Phase 6) | Traefik entrypoint configured; production DNS challenge scheduled. |
