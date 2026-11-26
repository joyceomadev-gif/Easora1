# Easorar SaaS Platform (Odoo 19 Community Multi-Tenant)

A multi-tenant SaaS platform built on Odoo 19 Community and Docker, styled with the **Easorar Theme** by Jetsoft.

The platform owner manages subscription plans, host servers, billing, and customer tenants from a central master Odoo instance. Customers register via self-service onboarding, and the system automatically provisions an isolated Odoo instance and PostgreSQL database in seconds (~10-15s) with seat caps, automated single-use SSO, suspension lockout, and subdomain routing.

---

## 1. Architecture Overview

```text
[ Incoming Web Requests ]
            │
            ▼
┌────────────────────────────────────────────────────────┐
│               Traefik v3 Reverse Proxy                 │
│  - Port 80 (HTTP)                                      │
│  - Routes app.localhost / localhost to Master Odoo     │
│  - Dynamically routes *.localhost to Tenant Containers │
└───────────┬────────────────────────────────┬───────────┘
            │                                │
  [saas_control_net]                  [saas_tenant_net]
            │                                │
            ▼                                ▼
┌─────────────────────────┐      ┌─────────────────────────┐
│       Master Odoo       │      │    Tenant Containers    │
│  - Image: odoo-client   │      │  - Image: odoo-tenant   │
│  - Module: saas_master  │      │  - Zero control-plane   │
│  - Plans, subscriptions │      │  - Module: saas_client  │
│  - Customer Portal      │      │  - Hardened capabilities│
│  - Asynchronous jobs    │      │  - One-Click SSO login  │
└───────────┬─────────────┘      └───────────┬─────────────┘
            │                                │
            │ (HMAC-SHA256 Auth)             │ (Isolated Role & DB)
            ▼                                ▼
┌─────────────────────────┐      ┌─────────────────────────┐
│   Provisioning Agent    │      │  PostgreSQL 16 Cluster  │
│  - FastAPI Microservice │      │  - odoo_template_base   │
│  - Persistent SQLite DB │◄────►│  - saas_master_db       │
│  - Fast DB cloner       │      │  - tenant_<id> DBs      │
└─────────────────────────┘      └─────────────────────────┘
```

### Core Components

1. **Master Control Center (`saas_master`):**
   - Installed on the master Odoo instance (`saas-master-odoo`), attached strictly to `saas_control_net`.
   - Manages subscription plans (`saas.plan`), host servers (`saas.server`), tenants (`saas.tenant`), customer contracts (`saas.contract`), and audit queues (`saas.job`).
   - Powers the self-service signup (`/saas/signup`) with real-time AJAX subdomain validation and customer portal (`/my/instances`).

2. **Provisioning Agent (`saas_agent` in `zgil-platform/`):**
   - Independent FastAPI microservice bound to `127.0.0.1:8000` on `saas_control_net` (inaccessible to tenants).
   - Exposes REST endpoints (`/health`, `POST /tenants`, `/suspend`, `/resume`, `/backup`, `/tenants/{id}/audit-users`, `DELETE`).
   - Authenticated with canonical HMAC-SHA256 signatures (`X-Signature`, `X-Timestamp`, `X-Nonce`) with SQLite-backed persistent replay cache (`nonces.sqlite`) and sliding TTL purge.
   - Uses the Docker Python SDK and PostgreSQL `psycopg2.sql` to clone databases and manage container lifecycles in ~10-15 seconds.

3. **Dedicated Customer Tenant Image (`odoo-tenant:19.0`):**
   - Built from `docker/Dockerfile.tenant` with zero control-plane code exposure (no `saas_master` code or models).
   - Contains only client-side modules (`saas_client`, `zgil_theme`, customer addons) and custom `wait-for-psql.py` database targeter.
   - Pre-installed in every tenant database with seat enforcement, single-use SSO, and anti-tamper guards.

4. **Tenant Bridge Module (`saas_client`):**
   - Pre-installed in every tenant database.
   - Enforces internal user seat caps (`res.users` constraint with row locking).
   - Provides single-use, tenant-bound SSO authentication handoff (`/saas/auth/sso`).
   - Protects core SaaS modules from uninstallation by tenant admins.

5. **Easorar Theme (`zgil_theme`):**
   - Modern backend UI with custom brand tokens (`#0F6B63` teal, `#E4F1EF` mint), vertical sidebar navigation, and card home screen.
   - Server-wide loaded on master and all tenant instances.

---

## 2. Quickstart & Operator Runbook

### Step 1: Environment Setup

Copy `.env.example` to `.env` and configure your credentials:

```bash
cp .env.example .env
```

Review the values in `.env`:
- `DB_PASSWORD`: Password for PostgreSQL roles (master and tenant isolation).
- `AGENT_SECRET`: Shared secret used for HMAC communication between master Odoo and the provisioning agent.
- `BASE_DOMAIN`: Base routing domain (defaults to `localhost` for local dev).

---

### Step 2: Boot the SaaS Core Stack

Build and start the core platform containers (Traefik, PostgreSQL, Master Odoo, Provisioning Agent, and Tenant Image):

```bash
docker compose up -d --build
```

Compose automatically builds `odoo-client:latest` (master control plane), `saas-agent:latest` (provisioning agent), and `odoo-tenant:19.0` (dedicated hardened customer instance image).

Verify that all core containers are healthy:

```bash
docker compose ps
```

Expected output:
- `saas-traefik` (Port `80:80`, attached to `saas_control_net` and `saas_tenant_net`)
- `saas-master-db` (Port `127.0.0.1:5432:5432`, attached to `saas_control_net` and `saas_tenant_net`)
- `saas-master-odoo` (Attached strictly to `saas_control_net`)
- `saas-agent` (Port `127.0.0.1:8000:8000`, attached strictly to `saas_control_net`)

---

### Step 3: Initialize the Baseline Template Databases

Tenant creation clones from a pre-initialized template in ~10-15 seconds instead of running a slow module initialization on every signup. Run the automated seeder script:

```bash
# Seed all templates (base platform + retail vertical)
python scripts/seed_template_db.py --template all

# Or seed only the minimal baseline
python scripts/seed_template_db.py --template base
```

This script:
1. Creates `odoo_template_base` (with `base`, `web`, `mail`, `mail_bot`, `zgil_theme`, and `saas_client`).
2. Optionally creates `odoo_template_retail` (cloned from base with Nigeria CoA, Point of Sale, Stock, and Accounting).
3. Terminates all active connections and connection-locks the template databases (`datallowconn = false`) to guarantee instantaneous, race-free cloning.

---

### Step 4: Initialize the Master Platform Database

Bootstrap the master database and install the `saas_master` suite:

```bash
docker compose exec -T master-odoo odoo -d saas_master_db -i base,web,mail,portal,zgil_theme,saas_master --stop-after-init
```

Now restart the master instance:

```bash
docker compose restart master-odoo
```

---

### Step 5: Access the SaaS Control Center

Open your browser to:
- **Master Admin:** `http://localhost/web` or `http://app.localhost/web`
- Log in with the administrator account configured during initialization.
- Navigate to the **Easorar SaaS** menu to inspect:
  - **Host Servers:** Verify `Primary Local Docker Host` is online.
  - **Plans:** Inspect pre-configured bundles (`Poultry Farm Management Pro`, `Project Management Suite`, `Standard Business ERP`).
  - **Tenants:** Monitor running instances.

---

## 3. Customer Onboarding & Self-Service Flow

### How a signup flows through:
1. The customer's browser reaches Traefik.
2. Traefik forwards to the master Odoo.
3. The master tells the agent to build a tenant.
4. The agent clones a database in Postgres and starts the tenant container.
5. Traefik picks up the new container and routes the customer's subdomain to it.

### Step-by-Step Execution:
1. **Public Signup:** Customers visit `http://localhost/saas/signup`.
2. **Subdomain Validation:** As the customer types, `/saas/check_subdomain` validates length, characters, and uniqueness.
3. **Asynchronous Provisioning:** Upon submission:
   - A `saas.contract` and `saas.tenant` record are created in state `queued`.
   - A `saas.job` is scheduled, and the browser redirects to `/saas/provisioning/<access_token>`.
   - The background worker contacts `saas-agent` via HMAC, clones the database, reassigns table ownership to an isolated role, sets container resource limits (`--memory=512m`, `--cpus=0.5`), and attaches Traefik labels.
4. **Live Redirect:** The browser polling loop detects state `running` and redirects the customer directly to their new instance at `http://<subdomain>.localhost`.

---

## 4. Tenant Operations & Lifecycle Management

From the master instance (**Easorar SaaS -> Tenants**), administrators can manage any customer instance:

- **One-Click SSO Login:** Click **One-Click SSO Login** to generate a single-use HMAC token and open the tenant instance without needing user passwords.
- **Suspend Instance:** Shuts down the container and blocks user access while preserving all data.
- **Resume Instance:** Restarts the container and restores web routing.
- **Delete Instance:** Completely wipes the container, drops the PostgreSQL database and isolated role, and deletes the filestore volume.

---

## 5. Security & Isolation Architecture

- **Dual-Network Segmentation & Traefik L7 Isolation:** Control plane services (`saas-master-odoo` and `saas-agent`) run on `saas_control_net`. Customer instances run on `saas_tenant_net`. Tenant containers cannot resolve, connect to, or probe the provisioning agent (Port 8000). Furthermore, Traefik applies L7 client IP filters rejecting tenant subnet traffic (`!ClientIP('172.21.0.0/16')`) on the master control plane router, completely blocking tenants from reaching master endpoints via reverse proxy.
- **Zero Control-Plane Exposure (`odoo-tenant:19.0`):** Customer instances run on a dedicated tenant image built from `docker/Dockerfile.tenant` containing exclusively `saas_client` and `zgil_theme`. Master modules (`saas_master`) and control-plane models are completely absent from the image filesystem.
- **PostgreSQL Access Lockdown & Subnet HBA Hardening:**
  - `pg_hba.conf` subnet-level regex allowlist strictly restricts `saas_tenant_net` (`172.21.0.0/16`) to `/^usr_` roles only (`host all /^usr_ 172.21.0.0/16 scram-sha-256` followed by `host all all 172.21.0.0/16 reject`), immediately blocking `postgres`, `odoo`, and all administrative roles from tenant containers.
  - `REVOKE CONNECT ON DATABASE ... FROM PUBLIC` is enforced across `saas_master_db`, template databases, and every tenant database.
  - Master role `odoo` is explicitly excluded from tenant databases; each tenant operates strictly under its own isolated role (`usr_<hash>`) generated with `LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT CONNECTION LIMIT 25`.
  - Roles can only connect to their own assigned tenant database and cannot read from other tenants or master databases.
  - Ownership transfers (`ALTER TABLE/SEQUENCE/VIEW ... OWNER TO`) are strictly scoped to the tenant database's `public` schema, eliminating cluster-wide ownership reassignment risks.
- **Container Hardening:**
  - `cap_drop=["ALL"]` drops all Linux capabilities.
  - Whitelist: `cap_add=["CHOWN", "SETUID", "SETGID", "DAC_OVERRIDE"]` for minimal unprivileged execution.
  - `security_opt=["no-new-privileges:true"]` prevents privilege escalation.
  - `pids_limit=200` prevents runaway subprocess fork-bombs.
  - Enforced memory limits (`512MB` default) and CPU quotas (`0.5` cores default).
- **Persistent SQLite HMAC Replay Protection:**
  - Communication between the master and agent is signed with `HMAC-SHA256` incorporating HTTP method, path, timestamp, single-use nonce, and request body hash.
  - Nonces are stored atomically in a persistent SQLite database (`/var/lib/odoo/backups/nonces.sqlite`) with automatic sliding TTL expiration, surviving agent restarts.
- **Out-of-Band User Quota Enforcement:**
  - Active internal user seat limits are audited directly by the agent querying the tenant database (`SELECT count(*) FROM res_users WHERE active=true AND share=false`), preventing tenant admins from bypassing limits via server actions or code edits.
- **Single-Use SSO Tokens:** SSO handoff links expire in 60 seconds and enforce single-use nonce consumption.
- **Anti-Tampering & Client Config Lockout:** Tenant administrators are prohibited from uninstalling `saas_client` or `zgil_theme`. Additionally, `saas.client.config` access rights in `ir.model.access.csv` are strictly read-only (`1,0,0,0`) for `base.group_system`, preventing tenant administrators from modifying seat caps, plan definitions, or contract states via ORM or RPC.
- **Database Manager Disabled:** `list_db = False` is enforced in tenant and master configuration, protecting `/web/database/manager`.

---

## 6. Project Roadmap & Implementation Status

| Phase | Milestone | Scope & Deliverables | Status |
|---|---|---|---|
| **Phase 1** | Foundation & Architecture | Dual network topology, container specifications, PostgreSQL schema security, theme module | 🟢 Complete |
| **Phase 2** | Provisioning Engine | FastAPI agent, rapid template cloning (~5-10s), Traefik dynamic routing, persistent HMAC replay cache | 🟢 Complete |
| **Phase 3** | Self-Service Signup | Self-service registration (`/saas/signup`), AJAX subdomain validation, asynchronous provisioning polling | 🟢 Complete |
| **Phase 4** | Tenant Bridge & Security | `saas_client` seat cap enforcement, anti-tamper protections, single-use SSO handoff, trial expiry lockout | 🟢 Complete |
| **Phase 5** | Invoicing, Dunning & Portal | Automated subscription invoicing (`account.move`), dunning cron, customer portal billing tabs, public marketing landing page (`/`) | 🟢 Complete |
| **Phase 6** | Automated Operations | Scheduled backups to S3/remote storage, one-click restore UI, custom domains & automated TLS/ACME | 🟡 Roadmap |
| **Phase 7** | Scale & Clustering | Multi-server agent federation, distributed job queues, cross-region replication | 🟡 Roadmap |

