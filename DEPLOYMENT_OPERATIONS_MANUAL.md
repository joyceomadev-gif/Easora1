# Easorar SaaS Platform — Infrastructure & Deployment Operations Manual
**Jetsoft Cloud Infrastructure Team**  
*Target Audience: DevOps Engineers, Platform Administrators, Site Reliability Engineers (SRE)*  
*Document Version: 1.0.0 | Release: Odoo 19 Community Edition Multi-Tenant Engine*

---

## 1. Executive Overview & Platform Architecture

The **Easorar SaaS Platform** by Jetsoft provides isolated, high-performance Odoo 19 Community ERP and POS instances for retail and SME businesses. The platform achieves physical and cryptographic isolation between tenants without sacrificing multi-tenant density or operational efficiency.

### High-Level Topology Diagram

```
                              Internet (HTTPS 443 / HTTP 80)
                                            │
                                            ▼
                             ┌─────────────────────────────┐
                             │     Traefik v3 Edge Proxy   │
                             │  (Let's Encrypt Wildcard)   │
                             └──────────────┬──────────────┘
                                            │
                  ┌─────────────────────────┴─────────────────────────┐
                  │                                                   │
                  ▼                                                   ▼
        ┌──────────────────┐                                ┌──────────────────┐
        │  SaaS Control    │                                │ Isolated Tenant  │
        │  Plane (Master)  │                                │ Containers       │
        │  easorar.com     │                                │ *.easorar.com    │
        │  app.easorar.com │                                │                  │
        └─────────┬────────┘                                └─────────┬────────┘
                  │                                                   │
                  │ saas_control_net (172.24.0.0/16)                  │ saas_tenant_net (172.21.0.0/16)
                  ▼                                                   ▼
        ┌──────────────────┐                                ┌──────────────────┐
        │ Provision Agent  │─────── Docker Socket ─────────►│ PostgreSQL 16    │
        │ (FastAPI HMAC)   │                                │ (Regex HBA Auth) │
        └──────────────────┘                                └──────────────────┘
```

### Core Architecture Axioms
1. **Zero Control-Plane Exposure:** Tenant containers run a stripped `odoo-tenant:19.0` image containing only client modules (`saas_client`, `zgil_theme`, retail business addons). The master control module (`saas_master`) is completely absent from tenant images and file mounts.
2. **Strict Dual-Network Boundary:** Master services live on `saas_control_net` (`172.24.0.0/16`). Tenant containers live exclusively on `saas_tenant_net` (`172.21.0.0/16`). Tenant containers have zero physical or DNS routing to the master Odoo backend or the provisioning agent.
3. **Database-Level Least Privilege:** Each tenant owns an isolated database and an unprivileged PostgreSQL user (`usr_<hash>`). The master `odoo` user has zero permissions on tenant databases. The database cluster enforces a strict regex allowlist in `pg_hba.conf`.
4. **Hardware & Capability Hardening:** Tenant containers execute with `cap_drop: ALL`, minimal capability additions (`CHOWN`, `SETUID`, `SETGID`, `DAC_OVERRIDE`), `no-new-privileges: true`, process limits (`pids_limit: 200`), and explicit CPU/RAM quotas.

---

## 2. Infrastructure Specifications & Sizing Guide

### 2.1 Hardware Requirements

| Tenant Tier | Active Tenants | Recommended vCPU | Recommended RAM | Storage (NVMe SSD) | Network |
|---|---|---|---|---|---|
| **Starter / PoC** | 1 – 15 | 4 vCPUs | 8 GB RAM | 80 GB NVMe | 100 Mbps |
| **Production Scale** | 15 – 60 | 8 vCPUs | 16 – 32 GB RAM | 250 GB NVMe | 1 Gbps |
| **High-Density Enterprise** | 60 – 200 | 16 – 32 vCPUs | 64 – 128 GB RAM | 1 TB NVMe (RAID-10) | 1 Gbps+ |

*Storage Note:* All database and filestore mounts **must** reside on high-IOPS NVMe storage. PostgreSQL 16 `CREATE DATABASE ... WITH TEMPLATE` takes advantage of underlying filesystem copy-on-write (CoW) if deployed on Btrfs/ZFS, reducing database clone times from ~2s to <200ms.

### 2.2 Host Operating System Pre-requisites
* **Supported Distributions:** Ubuntu 22.04 LTS / Ubuntu 24.04 LTS, Debian 12 (Bookworm).
* **Required Software:**
  * Docker Engine v26.0+ (Official Docker CE repo, avoid snap/distro builds).
  * Docker Compose v2.26+.
  * Python 3.12+ (for operational scripts).
  * `curl`, `jq`, `openssl`, `git`, `tar`, `gzip`.

### 2.3 Kernel & System Tuning (`/etc/sysctl.d/99-easorar.conf`)

Add the following kernel parameters to support high container density and database connections:

```ini
# /etc/sysctl.d/99-easorar.conf

# Virtual Memory & Swappiness
vm.swappiness=10
vm.max_map_count=262144
vm.overcommit_memory=1

# File Descriptors & Process Capacity
fs.file-max=2097152
fs.inotify.max_user_instances=8192
fs.inotify.max_user_watches=524288

# Network Socket Optimization
net.core.somaxconn=4096
net.ipv4.tcp_max_syn_backlog=4096
net.ipv4.ip_local_port_range=10240 65535
net.ipv4.tcp_fin_timeout=15
```

Apply immediately:
```bash
sudo sysctl --system
```

Set system ulimits in `/etc/security/limits.d/99-easorar.conf`:
```ini
* soft nofile 65536
* hard nofile 1048576
* soft nproc 32768
* hard nproc 65536
```

---

## 3. Network Topology & Security Boundary Setup

### 3.1 Static Subnet Architecture

The platform uses statically pinned IPAM subnets to guarantee deterministic firewall filtering and PostgreSQL HBA routing:

| Network Name | Subnet Range | Gateway | Attached Containers | Access Rules |
|---|---|---|---|---|
| `saas_control_net` | `172.24.0.0/16` | `172.24.0.1` | `saas-traefik`, `saas-master-odoo`, `saas-agent`, `saas-master-db` | Internal control traffic only. Agent bound to `127.0.0.1:8000`. |
| `saas_tenant_net` | `172.21.0.0/16` | `172.21.0.1` | `saas-traefik`, `tenant-*`, `saas-master-db` | Tenant HTTP & isolated DB traffic only. Zero access to control net. |

### 3.2 Traefik L7 Reverse-Proxy Filtering

Traefik serves as the unified ingress point on ports 80 and 443. To prevent tenant containers from accessing the master Odoo backend through internal proxy headers, Traefik enforces an L7 ClientIP rejection filter in `docker-compose.yml`:

```yaml
- "traefik.http.routers.master.rule=(Host(`${BASE_DOMAIN:-localhost}`) || Host(`app.${BASE_DOMAIN:-localhost}`)) && !ClientIP(`${TENANT_SUBNET:-172.21.0.0/16}`)"
```

*Verification:* If a malicious tenant executes `curl http://saas-traefik/web/login -H "Host: easorar.com"`, Traefik immediately terminates the request with **HTTP 404 Not Found**.

---

## 4. PostgreSQL 16 Hardening & Database Architecture

### 4.1 Cluster Initialization Scripts (`docker/init/`)

When the PostgreSQL container initializes for the first time, two critical scripts execute automatically:

1. **`01-create-odoo-role.sh`:**
   * Creates the `odoo` role for the master Odoo container.
   * Explicitly sets `NOSUPERUSER`, `NOCREATEROLE`, and **`NOCREATEDB`**.
   * Master `odoo` role has zero database-creation or cluster modification rights.
2. **`02-hba-hardening.sh`:**
   * Injects regex-based access control rules into `/var/lib/postgresql/data/pg_hba.conf`:
   ```conf
   # SaaS Multi-Tenant Subnet Allowlist
   host all /^usr_ 172.21.0.0/16 scram-sha-256
   host all all 172.21.0.0/16 reject
   ```
   * **Security Rule:** Over `saas_tenant_net` (`172.21.0.0/16`), only usernames matching `/^usr_` are permitted to authenticate using SCRAM-SHA-256. Any connection attempt by `postgres`, `odoo`, or non-conforming roles is rejected outright.

### 4.2 Database Role Least-Privilege Policy

| Role Name | Scope | Permissions |
|---|---|---|
| `postgres` | Cluster Superuser | Internal use only by `saas-agent` for DB cloning, drop, and maintenance. Never exposed to web containers. |
| `odoo` | Master DB Only | Owns `saas_master_db`. Stripped of `CREATEDB`. Denied `CONNECT` on all tenant databases. |
| `usr_<hash>` | Dedicated Tenant DB | Auto-generated random 32-char password. Granted `CONNECT` only on `db_<subdomain>`. Owns `public` schema tables/views. `CONNECTION LIMIT 25`. |

---

## 5. Domain, DNS & Production Wildcard SSL (Traefik v3)

### 5.1 DNS Records Setup (Cloudflare / Route53 / Registrar)

Configure the following records at your public DNS provider:

| Type | Name | Content / Target | Proxy Status | Note |
|---|---|---|---|---|
| **A** | `easorar.com` | `<SERVER_PUBLIC_IP>` | DNS Only (or Proxied) | Root domain / SaaS landing page |
| **A** | `app.easorar.com` | `<SERVER_PUBLIC_IP>` | DNS Only (or Proxied) | Master SaaS control plane |
| **A** | `*.easorar.com` | `<SERVER_PUBLIC_IP>` | DNS Only (or Proxied) | **Wildcard for all tenant subdomains** |

### 5.2 Traefik Wildcard ACME Configuration (Let's Encrypt DNS-01)

To automatically generate and renew a wildcard certificate (`*.easorar.com`), update `docker/traefik/traefik.yml` to use the DNS-01 challenge with your DNS provider (example: Cloudflare):

```yaml
entryPoints:
  web:
    address: ":80"
    http:
      redirections:
        entryPoint:
          to: websecure
          scheme: https
  websecure:
    address: ":443"

certificatesResolvers:
  letsencrypt:
    acme:
      email: "admin@jetsoft.com"
      storage: "/etc/traefik/acme.json"
      dnsChallenge:
        provider: "cloudflare"
        delayBeforeCheck: 30
        resolvers:
          - "1.1.1.1:53"
          - "8.8.8.8:53"
```

In `docker-compose.yml`, pass the API credentials to Traefik:
```yaml
services:
  traefik:
    environment:
      - CF_DNS_API_TOKEN=<YOUR_CLOUDFLARE_API_TOKEN>
```

Set permissions on the ACME storage volume:
```bash
touch docker/traefik/acme.json
chmod 600 docker/traefik/acme.json
```

---

## 6. Cold-Start Platform Deployment Runbook

Follow these steps sequentially to deploy Easorar SaaS on a clean server:

### Step 1: Clone Repository & Create Secure Environment

```bash
git clone git@github.com:jetsoft/odoo-client.git /opt/easorar-saas
cd /opt/easorar-saas
cp .env.example .env
```

Generate high-entropy cryptographic secrets:
```bash
# Generate 64-char hex strings
AGENT_SECRET=$(openssl rand -hex 32)
POSTGRES_PASSWORD=$(openssl rand -hex 24)

# Apply to .env
sed -i "s|^AGENT_SECRET=.*|AGENT_SECRET=${AGENT_SECRET}|" .env
sed -i "s|^DB_PASSWORD=.*|DB_PASSWORD=${POSTGRES_PASSWORD}|" .env
sed -i "s|^BASE_DOMAIN=.*|BASE_DOMAIN=easorar.com|" .env
sed -i "s|^DEFAULT_TEMPLATE_DB=.*|DEFAULT_TEMPLATE_DB=odoo_template_retail|" .env
```

### Step 2: Build Images

Build both the master control image and the isolated tenant image:
```bash
docker compose build
```
*Note:* `odoo-tenant` is configured with `scale: 0`, so Compose builds the image without starting an idle tenant container.

### Step 3: Boot Core Infrastructure

```bash
docker compose up -d db traefik agent
```

Verify service health:
```bash
# 1. Check PostgreSQL health and HBA regex script execution
docker compose logs db | grep -E "(BEGIN_SAAS_TENANT_NET_HARDENING|ready to accept connections)"

# 2. Check Agent health & HMAC listener
docker compose logs agent | grep -E "Uvicorn running on http://127.0.0.1:8000"
```

### Step 4: Seed Baseline Template Databases

Before the master control plane starts accepting customer signups, generate the golden template databases (`odoo_template_base` and `odoo_template_retail`):

```bash
python scripts/seed_template_db.py
```

*Verification:*
```bash
docker compose exec db psql -U postgres -c "\l"
# Expected databases listed:
# - postgres
# - odoo_template_base
# - odoo_template_retail
```

### Step 5: Start Master SaaS Odoo & Initialize Master DB

```bash
docker compose up -d master-odoo
```

Watch the master initialization:
```bash
docker compose logs -f master-odoo
```

Once running, set the public base domain parameter in Odoo:
```bash
docker compose exec -T master-odoo odoo shell -d saas_master_db --no-http << 'EOF'
env['ir.config_parameter'].sudo().set_param('saas.base_domain', 'easorar.com')
env['ir.config_parameter'].sudo().set_param('web.base.url', 'https://easorar.com')
env.cr.commit()
print("System parameters set: saas.base_domain=easorar.com")
EOF
```

---

## 7. High-Severity Emergency Runbook (When the SaaS is DOWN)

### Incident Matrix

| Symptom | Severity | Probable Root Cause | First Action |
|---|---|---|---|
| **All sites return HTTP 502 / 504** | **P1 (Critical)** | Traefik dead, Docker daemon crashed, or Host OOM | Section 7.1 |
| **Tenants report "Internal Server Error"** | **P1 (Critical)** | PostgreSQL cluster locked or connection limit exhausted | Section 7.2 |
| **New signups fail; existing sites work** | **P2 (Major)** | Agent down, SQLite replay desync, or capacity full | Section 7.3 |
| **Individual tenant container down** | **P3 (Moderate)** | Bad custom addon, syntax error, or tenant OOM kill | Section 7.4 |

---

### 7.1 Incident: Total Platform Outage (HTTP 502/504 Everywhere)

#### Step 1: Check Docker Daemon & Host Resource Pressure
```bash
# Check if Docker engine is responsive
docker ps -q > /dev/null || sudo systemctl restart docker

# Inspect system memory and OOM kills
free -h
dmesg -T | grep -i -E "(oom|out of memory|killed process)"
```

#### Step 2: Inspect Traefik Edge Router
```bash
docker ps -a --filter "name=saas-traefik"
docker logs --tail 100 saas-traefik

# If Traefik is stopped or unhealthy:
docker compose restart traefik
```

#### Step 3: Check Core Stack Containers
```bash
docker compose ps

# If db or agent is down, start them in order:
docker compose up -d db
docker compose up -d agent
docker compose up -d master-odoo
```

---

### 7.2 Incident: PostgreSQL Cluster Failure or Connection Exhaustion

#### Step 1: Inspect PostgreSQL Logs
```bash
docker compose logs --tail 100 db | grep -i -E "(fatal|panic|error|too many connections)"
```

#### Step 2: Query Active Connections & Locked Queries
```bash
docker compose exec db psql -U postgres -c "
SELECT count(*), state, usename FROM pg_stat_activity GROUP BY state, usename;
"

# Find long-running blocking queries (> 60 seconds):
docker compose exec db psql -U postgres -c "
SELECT pid, now() - pg_stat_activity.query_start AS duration, query, state 
FROM pg_stat_activity 
WHERE (now() - pg_stat_activity.query_start) > interval '60 seconds'
AND state != 'idle';
"
```

#### Step 3: Terminate Stuck / Orphan Queries
```bash
docker compose exec db psql -U postgres -c "
SELECT pg_terminate_backend(pid) 
FROM pg_stat_activity 
WHERE (now() - pg_stat_activity.query_start) > interval '120 seconds' 
AND pid <> pg_backend_pid() 
AND usename != 'postgres';
"
```

#### Step 4: If Database Engine is Frozen / Corrupted:
```bash
# Graceful stop
docker compose stop db
# Ensure no lingering postgres process
docker compose start db
# Verify recovery
docker compose exec db psql -U postgres -c "SELECT version();"
```

---

### 7.3 Incident: Provisioning Agent Dead or Replay Database Locked

#### Step 1: Check Agent Service & Port 8000
```bash
docker compose logs --tail 100 agent
curl -s http://127.0.0.1:8000/health || echo "AGENT DOWN"
```

#### Step 2: Handle SQLite Nonce Database Locking
The agent stores HMAC replay nonces in `/var/lib/odoo/backups/nonces.sqlite`. If the host experienced an ungraceful shutdown, SQLite may report `database is locked`.

```bash
# Check lock state
docker compose exec agent ls -la /var/lib/odoo/backups/nonces.sqlite*

# If locked / corrupted, safely rotate:
docker compose stop agent
docker compose exec db sh -c "mv /var/lib/odoo/backups/nonces.sqlite /var/lib/odoo/backups/nonces.sqlite.bak.$(date +%s)"
docker compose start agent
```

---

### 7.4 Incident: Tenant Network Routing Breakdown

If a tenant container is running but Traefik returns `404 Not Found`:

#### Step 1: Inspect Traefik Routing Table
```bash
# Query Traefik dynamic API (if enabled) or inspect container labels
docker inspect tenant-<subdomain> --format '{{json .Config.Labels}}' | jq
```
Verify that:
1. `traefik.enable` is `"true"`.
2. `traefik.http.routers.tenant-<subdomain>.rule` equals `Host('<subdomain>.easorar.com')`.
3. The container is attached to `saas_tenant_net`.

#### Step 2: Re-attach Network if Dropped
```bash
docker network connect saas_tenant_net tenant-<subdomain>
docker restart tenant-<subdomain>
```

---

## 8. Backup & Full Disaster Recovery (DR)

### 8.1 Automated Nightly Backup Script (`/opt/easorar-saas/scripts/backup_cluster.sh`)

Deploy this script via cron (`0 2 * * *`):

```bash
#!/usr/bin/env bash
set -eo pipefail

BACKUP_DIR="/var/backups/easorar/$(date +%Y-%m-%d)"
mkdir -p "${BACKUP_DIR}"

echo "[1/3] Backing up PostgreSQL Cluster..."
docker exec -t saas-master-db pg_dumpall -U postgres --clean | gzip > "${BACKUP_DIR}/postgres_cluster.sql.gz"

echo "[2/3] Backing up Shared Filestores..."
tar -czf "${BACKUP_DIR}/filestores.tar.gz" -C /var/lib/docker/volumes odoo-filestore

echo "[3/3] Backing up Environment & Config..."
tar -czf "${BACKUP_DIR}/config.tar.gz" /opt/easorar-saas/.env /opt/easorar-saas/docker/traefik/acme.json

echo "Backup complete: ${BACKUP_DIR}"
# Upload to S3 / Remote Storage:
# aws s3 sync "${BACKUP_DIR}" s3://jetsoft-backups-easorar/$(date +%Y-%m-%d)/
```

### 8.2 Full Bare-Metal Restoration Runbook

In the event of complete server destruction:
1. Provision a fresh server, install Docker and Docker Compose per Section 2.
2. Clone repository to `/opt/easorar-saas`.
3. Restore `.env` and `acme.json` from `config.tar.gz`.
4. Run `docker compose up -d db`.
5. Restore database cluster:
   ```bash
   gunzip -c postgres_cluster.sql.gz | docker exec -i saas-master-db psql -U postgres
   ```
6. Restore filestores:
   ```bash
   tar -xzf filestores.tar.gz -C /var/lib/docker/volumes/
   ```
7. Launch stack:
   ```bash
   docker compose up -d
   ```
8. Re-provision or start tenant containers using the agent or management scripts. All tenant data and configurations remain completely intact.
