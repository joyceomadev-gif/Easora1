# Easorar SaaS Platform — Production Deployment Guide

This guide describes how to deploy the Easorar multi-tenant SaaS platform to production using your public domain (**`easorar.com`**), enabling automatic wildcard routing and automated SSL for all tenant instances (e.g. `client.easorar.com`).

---

## Architecture Overview

```
                      Internet (HTTPS 443 / HTTP 80)
                                    │
                                    ▼
                     ┌─────────────────────────────┐
                     │     Traefik Edge Proxy      │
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
          │ saas_control_net                                  │ saas_tenant_net
          ▼                                                   ▼
┌──────────────────┐                                ┌──────────────────┐
│ Provision Agent  │─────── Docker Socket ─────────►│ PostgreSQL 16    │
│ (FastAPI HMAC)   │                                │ (Scoped Roles)   │
└──────────────────┘                                └──────────────────┘
```

---

## 1. Domain & DNS Configuration (Registrar / Cloudflare)

To allow any tenant subdomain (e.g., `client.easorar.com`) to resolve automatically to your server without manual DNS changes per customer, configure the following DNS records at your domain provider (e.g., Cloudflare, Route53, Namecheap):

| Record Type | Name / Host | Target / Value | TTL | Note |
|---|---|---|---|---|
| **A** | `@` (or `easorar.com`) | `<YOUR_SERVER_PUBLIC_IP>` | Auto / 300s | Root domain / SaaS landing page |
| **A** | `app` | `<YOUR_SERVER_PUBLIC_IP>` | Auto / 300s | SaaS master portal / control plane |
| **A** | `*` (wildcard) | `<YOUR_SERVER_PUBLIC_IP>` | Auto / 300s | **Enables all `*.easorar.com` tenant instances** |

> [!NOTE]
> If using Cloudflare proxy (orange cloud), ensure WebSockets are enabled. For wildcard SSL generation via Let's Encrypt DNS-01 challenge in Traefik, see Section 3 below.

---

## 2. Setting `BASE_DOMAIN` in Configuration

Switching from `localhost` to `easorar.com` requires only updating the configuration variables.

### A. Update `.env` on Your Production Server

In your `.env` file:
```dotenv
# ==============================================================================
# Production Domain Configuration
# ==============================================================================
BASE_DOMAIN=easorar.com

# PostgreSQL Configuration
DB_PORT=5432
DB_PASSWORD=<STRONG_RANDOM_POSTGRES_PASSWORD>

# SaaS Provisioning Agent Security
AGENT_SECRET=<STRONG_64_CHAR_HEX_SECRET>

# Default Template Database for New Signups
DEFAULT_TEMPLATE_DB=odoo_template_retail

# Tenant Network Subnet
TENANT_SUBNET=172.21.0.0/16
```

### B. Update Odoo SaaS System Parameter

Log in to the master database or run the following command once to set the base domain for customer onboarding forms:

```bash
docker compose exec -T master-odoo odoo shell -d saas_master_db --no-http << 'EOF'
env['ir.config_parameter'].sudo().set_param('saas.base_domain', 'easorar.com')
env.cr.commit()
print("SaaS Base Domain set to:", env['ir.config_parameter'].sudo().get_param('saas.base_domain'))
EOF
```

When this is set:
- The public signup page at `https://easorar.com/saas/signup` automatically displays `https://[company].easorar.com`.
- Tenant URL generation computes `https://[subdomain].easorar.com`.
- SSO redirects route to `https://[subdomain].easorar.com/saas/auth/sso?...`.

---

## 3. Production HTTPS & Wildcard SSL (Traefik)

In production, Traefik handles Let's Encrypt TLS certificates automatically.

Update the `traefik` service in `docker-compose.yml` to enable HTTPS and DNS-01 challenges for `*.easorar.com`:

```yaml
  traefik:
    image: traefik:v3.1
    container_name: saas-traefik
    restart: unless-stopped
    command:
      - "--providers.docker=true"
      - "--providers.docker.exposedbydefault=false"
      - "--entrypoints.web.address=:80"
      - "--entrypoints.websecure.address=:443"
      # Auto-redirect HTTP to HTTPS in production
      - "--entrypoints.web.http.redirections.entrypoint.to=websecure"
      - "--entrypoints.web.http.redirections.entrypoint.scheme=https"
      # Let's Encrypt ACME Configuration
      - "--certificatesresolvers.letsencrypt.acme.email=admin@easorar.com"
      - "--certificatesresolvers.letsencrypt.acme.storage=/letsencrypt/acme.json"
      - "--certificatesresolvers.letsencrypt.acme.dnschallenge=true"
      - "--certificatesresolvers.letsencrypt.acme.dnschallenge.provider=cloudflare"
    environment:
      - CF_DNS_API_TOKEN=${CLOUDFLARE_DNS_API_TOKEN}
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock:ro
      - traefik-certificates:/letsencrypt
    networks:
      - saas_control_net
      - saas_tenant_net
```

---

## 4. How Tenant Container Routing Works Dynamically

When a customer signs up on `https://easorar.com/saas/signup`:
1. `saas-agent` receives the provisioning request and spawns a new tenant container `tenant-<subdomain>`.
2. It tags the container with dynamic Traefik labels:
   ```python
   labels = {
       "traefik.enable": "true",
       "traefik.docker.network": "saas_tenant_net",
       "traefik.http.routers.tenant-acme.rule": "Host(`acme.easorar.com`)",
       "traefik.http.routers.tenant-acme.entrypoints": "websecure",
       "traefik.http.routers.tenant-acme.tls": "true",
       "traefik.http.routers.tenant-acme.tls.certresolver": "letsencrypt",
       "traefik.http.services.tenant-acme.loadbalancer.server.port": "8069",
   }
   ```
3. Traefik detects the new container via Docker socket events within **milliseconds** and immediately starts serving traffic for `https://acme.easorar.com` with valid TLS.
4. **Zero reload, zero downtime, and zero manual server configuration required.**

---

## 5. Deployment Step-by-Step Checklist

1. [ ] Point `@`, `app`, and `*` DNS records to your production server IP.
2. [ ] Clone the repository onto the production server.
3. [ ] Copy `.env.example` to `.env` and fill in:
   - `BASE_DOMAIN=easorar.com`
   - Secure random passwords for `DB_PASSWORD` and `AGENT_SECRET`.
4. [ ] Build the tenant hardened image:
   ```bash
   docker build -t odoo-tenant:19.0 -f docker/Dockerfile.tenant .
   ```
5. [ ] Launch the SaaS stack:
   ```bash
   docker compose up -d
   ```
6. [ ] Seed the template databases:
   ```bash
   Get-Content scripts/seed_template_db.py -Raw | docker compose exec -T master-odoo odoo shell -d saas_master_db --no-http
   ```
7. [ ] Set the base domain in system parameters:
   ```bash
   docker compose exec -T master-odoo odoo shell -d saas_master_db --no-http -c "env['ir.config_parameter'].sudo().set_param('saas.base_domain', 'easorar.com'); env.cr.commit()"
   ```
8. [ ] Test signup at `https://easorar.com/saas/signup` with an end-to-end trial instance creation.

---

## 6. PostgreSQL Connection Pooling (PgBouncer) Threshold

- **Current Baseline:** PostgreSQL `max_connections = 250` and each Odoo container defaults to `db_maxconn = 32` in `docker/odoo.conf`.
- **Saturation Threshold (~20 Tenants):** Even with idle/low-concurrency tenants holding 5–12 connections each (plus `saas-master-odoo`, `saas-agent`, and ephemeral install/backup sessions), **20+ active tenants** approaches the 250-connection ceiling during concurrent bursts or module upgrades.
- **Action Before >20 Tenants:**
  1. Deploy **PgBouncer** (`transaction` pooling mode, `pool_mode = transaction`, `max_client_conn = 1000`, `default_pool_size = 20` per DB/user) on `saas_control_net` / `saas_tenant_net`.
  2. Point tenant `HOST` / `db_host` to `pgbouncer:6432` while keeping `saas-agent` superuser DDL/backup/restore operations pointed directly at `db:5432`.
  3. Lower `db_maxconn` in `docker/odoo.conf` from `32` to `8–16` for 512 MiB / 1 GiB single-worker tenant containers.
