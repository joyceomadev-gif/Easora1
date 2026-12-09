import hmac
import hashlib
import logging
import socket
import ssl
import time
import os
import ipaddress

_logger = logging.getLogger("saas_agent")
from fastapi import FastAPI, HTTPException, Request, Header, Depends
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.schemas import (
    TenantCreateRequest,
    TenantInstallModulesRequest,
    TenantUpgradeRequest,
    TenantResumeRequest,
    TenantExpiryRequest,
    TenantResponse,
    TenantActionResponse,
    JobStatusResponse,
    HealthResponse,
)
import sqlite3
from app.db_service import (
    get_superuser_connection,
    check_postgres_health,
    database_exists,
    list_template_databases,
    clone_database,
    seed_tenant_database,
    demote_tenant_admin,
    restore_tenant_table_ownership,
    validate_modules_in_db,
    validate_plan_entitlement,
    set_upgrade_triggers_enabled,
    update_tenant_status,
    update_tenant_expiry,
    drop_database,
    backup_database,
    restore_database,
    database_exists,
    count_active_tenant_users,
    harden_postgres_cluster,
)
from app.docker_service import (
    check_docker_health,
    count_tenant_containers,
    get_available_tenant_addons,
    get_tenant_db_env,
    install_tenant_modules,
    upgrade_saas_client_module,
    upgrade_tenant_modules,
    create_tenant_container,
    suspend_tenant_container,
    resume_tenant_container,
    delete_tenant_container,
    is_tenant_container_running,
    tenant_container_exists,
    backup_filestore,
    restore_filestore,
    restart_tenant_container,
)

app = FastAPI(
    title="Easorar SaaS Provisioning Agent",
    description="Agent service executing Docker & PostgreSQL tenant provisioning for Easorar SaaS Platform",
    version="1.0.0",
)

TENANT_SUBNET_STR = os.getenv("TENANT_SUBNET", "172.21.0.0/16")
try:
    TENANT_NETWORK = ipaddress.ip_network(TENANT_SUBNET_STR)
except Exception:
    TENANT_NETWORK = None

@app.middleware("http")
async def block_tenant_subnet_middleware(request: Request, call_next):
    client_host = request.client.host if request.client else ""
    if client_host and TENANT_NETWORK:
        try:
            client_ip = ipaddress.ip_address(client_host)
            if client_ip in TENANT_NETWORK:
                return JSONResponse(status_code=403, content={"detail": "Forbidden: Tenant network access denied"})
        except Exception:
            pass
    return await call_next(request)

# Fix M1: Valid CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Persistent Replay Cache & HMAC Signature Verification (C2)
# ---------------------------------------------------------------------------
BACKUP_DIR = os.getenv("BACKUP_DIR", "/backups")
NONCE_DB_PATH = os.getenv("NONCE_DB_PATH", os.path.join(BACKUP_DIR, "nonces.sqlite"))
FALLBACK_NONCES: dict[str, float] = {}

def get_nonce_db():
    os.makedirs(os.path.dirname(NONCE_DB_PATH), exist_ok=True)
    conn = sqlite3.connect(NONCE_DB_PATH, timeout=5)
    with conn:
        conn.execute("CREATE TABLE IF NOT EXISTS seen_nonces (nonce TEXT PRIMARY KEY, expires_at REAL);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_nonces_exp ON seen_nonces (expires_at);")
    return conn

def check_and_record_nonce(nonce: str, ttl_seconds: int = 360) -> bool:
    """Atomically checks and records nonce with persistent SQLite. Returns True if valid, False if replayed."""
    now = time.time()
    try:
        conn = get_nonce_db()
        with conn:
            conn.execute("DELETE FROM seen_nonces WHERE expires_at < ?;", (now,))
            try:
                conn.execute("INSERT INTO seen_nonces (nonce, expires_at) VALUES (?, ?);", (nonce, now + ttl_seconds))
                return True
            except sqlite3.IntegrityError:
                return False
    except Exception:
        # Fallback to in-memory if storage is inaccessible
        if nonce in FALLBACK_NONCES and FALLBACK_NONCES[nonce] >= now:
            return False
        FALLBACK_NONCES[nonce] = now + ttl_seconds
        return True

async def verify_agent_auth(
    request: Request,
    x_signature: str | None = Header(default=None, alias="X-Signature"),
    x_timestamp: str | None = Header(default=None, alias="X-Timestamp"),
    x_nonce: str | None = Header(default=None, alias="X-Nonce"),
):
    if settings.DEV_MODE and not x_signature:
        return True

    if not x_signature or not x_timestamp or not x_nonce:
        raise HTTPException(status_code=401, detail="Missing required HMAC authentication headers (X-Signature, X-Timestamp, X-Nonce)")

    # 1. Timestamp drift check (within 300 seconds)
    try:
        ts = int(x_timestamp)
        now = time.time()
        if abs(now - ts) > 300:
            raise HTTPException(status_code=401, detail="Request timestamp out of allowed drift window (300s)")
    except ValueError:
        raise HTTPException(status_code=401, detail="Invalid timestamp format")

    # 2. Persistent Nonce replay protection
    if not check_and_record_nonce(x_nonce, ttl_seconds=360):
        raise HTTPException(status_code=403, detail="Nonce has already been used (replay attack detected)")

    # 3. Read and hash request body
    body_bytes = await request.body()
    body_hash = hashlib.sha256(body_bytes).hexdigest()

    # 4. Construct canonical message: METHOD:PATH:TIMESTAMP:NONCE:BODY_HASH
    method = request.method.upper()
    path = request.url.path
    canonical_message = f"{method}:{path}:{x_timestamp}:{x_nonce}:{body_hash}".encode("utf-8")

    # 5. Verify HMAC-SHA256
    expected_sig = hmac.new(settings.AGENT_SECRET.encode("utf-8"), canonical_message, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_sig, x_signature):
        raise HTTPException(status_code=403, detail="Invalid HMAC authentication signature")

    return True

# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.on_event("startup")
def on_startup():
    try:
        harden_postgres_cluster()
    except Exception as e:
        print(f"PostgreSQL hardening warning on startup: {e}")

@app.get("/templates", dependencies=[Depends(verify_agent_auth)])
def get_templates():
    """Dynamically discovers available template databases from PostgreSQL."""
    return {"templates": list_template_databases()}


@app.post("/tenants/{tenant_id}/install-modules", response_model=TenantActionResponse, dependencies=[Depends(verify_agent_auth)])
def install_modules_for_tenant(tenant_id: str, req: TenantInstallModulesRequest):
    """Installs additional modules on an existing tenant using the semaphore-capped install container."""
    db_name, _ = resolve_tenant_db_and_role(tenant_id)
    if not database_exists(db_name):
        raise HTTPException(status_code=404, detail=f"Tenant database '{db_name}' not found.")
    if req.plan_code:
        ent_errors = validate_plan_entitlement(req.plan_code, req.modules)
        if ent_errors:
            raise HTTPException(status_code=403, detail=f"Plan entitlement validation failed: {'; '.join(ent_errors)}")
    mod_errors = validate_modules_in_db(db_name, req.modules, available_addons=get_available_tenant_addons())
    if mod_errors:
        raise HTTPException(status_code=400, detail=f"Module pre-flight validation failed: {'; '.join(mod_errors)}")
    try:
        db_user, db_password = get_tenant_db_env(tenant_id)
        restore_tenant_table_ownership(target_db=db_name, tenant_role=db_user)
        try:
            install_tenant_modules(
                tenant_id=tenant_id,
                db_name=db_name,
                db_user=db_user,
                db_password=db_password,
                modules=req.modules,
            )
        finally:
            demote_tenant_admin(target_db=db_name, tenant_role=db_user)
        restart_tenant_container(tenant_id)
        return TenantActionResponse(
            tenant_id=tenant_id,
            action="install_modules",
            status="done",
            message=f"Installed modules {req.modules} on tenant '{tenant_id}'.",
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Module installation failed: {str(e)}")


@app.post("/tenants/{tenant_id}/migrate-lockdown", response_model=TenantActionResponse, dependencies=[Depends(verify_agent_auth)])
def migrate_tenant_lockdown(tenant_id: str):
    """Idempotent migration for existing tenants: backup -> upgrade saas_client -> demote/triggers/ownership -> restart."""
    db_name, _ = resolve_tenant_db_and_role(tenant_id)
    if not database_exists(db_name):
        raise HTTPException(status_code=404, detail=f"Tenant database '{db_name}' not found.")

    os.makedirs(BACKUP_DIR, exist_ok=True)
    ts = int(time.time())
    db_file = f"{BACKUP_DIR}/{db_name}_premigration_{ts}.dump"
    tar_name = f"{db_name}_premigration_{ts}_filestore.tar.gz"
    try:
        backup_database(target_db=db_name, backup_path=db_file)
        backup_filestore(tenant_id=tenant_id, db_name=db_name, tar_name=tar_name)

        db_user, db_password = get_tenant_db_env(tenant_id)
        restore_tenant_table_ownership(target_db=db_name, tenant_role=db_user)
        set_upgrade_triggers_enabled(target_db=db_name, enabled=False)
        try:
            upgrade_saas_client_module(
                tenant_id=tenant_id,
                db_name=db_name,
                db_user=db_user,
                db_password=db_password,
            )
        finally:
            set_upgrade_triggers_enabled(target_db=db_name, enabled=True)
            demote_tenant_admin(target_db=db_name)

        restart_tenant_container(tenant_id)
        return TenantActionResponse(
            tenant_id=tenant_id,
            action="migrate_lockdown",
            status="done",
            message=f"Migrated tenant '{tenant_id}' (backup: {db_file}, {tar_name}).",
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Migration failed: {str(e)}")


@app.post("/tenants/{tenant_id}/upgrade-tenant", response_model=TenantActionResponse, dependencies=[Depends(verify_agent_auth)])
def upgrade_tenant(tenant_id: str, req: TenantUpgradeRequest):
    """Upgrades modules on a locked tenant safely: restores ownership -> -u in capped container -> re-locks in finally."""
    db_name, _ = resolve_tenant_db_and_role(tenant_id)
    if not database_exists(db_name):
        raise HTTPException(status_code=404, detail=f"Tenant database '{db_name}' not found.")
    mod_errors = validate_modules_in_db(db_name, req.modules)
    if mod_errors:
        raise HTTPException(status_code=400, detail=f"Module pre-flight validation failed: {'; '.join(mod_errors)}")

    try:
        db_user, db_password = get_tenant_db_env(tenant_id)
        restore_tenant_table_ownership(target_db=db_name, tenant_role=db_user)
        set_upgrade_triggers_enabled(target_db=db_name, enabled=False)
        try:
            upgrade_tenant_modules(
                tenant_id=tenant_id,
                db_name=db_name,
                db_user=db_user,
                db_password=db_password,
                modules=req.modules,
            )
        finally:
            set_upgrade_triggers_enabled(target_db=db_name, enabled=True)
            demote_tenant_admin(target_db=db_name, tenant_role=db_user)

        restart_tenant_container(tenant_id)
        return TenantActionResponse(
            tenant_id=tenant_id,
            action="upgrade_tenant",
            status="done",
            message=f"Upgraded modules {req.modules} on tenant '{tenant_id}'.",
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Tenant upgrade failed: {str(e)}")


@app.get("/health", response_model=HealthResponse)
def health_check():
    docker_ok = check_docker_health()
    pg_ok = check_postgres_health()
    running_count, total_count = count_tenant_containers()
    status = "healthy" if (docker_ok and pg_ok) else "degraded"

    return HealthResponse(
        status=status,
        docker_connected=docker_ok,
        postgres_connected=pg_ok,
        active_tenants=running_count,
        total_containers=total_count,
    )

# ---------------------------------------------------------------------------
# Tenant Resource Resolution & Lifecycle Helpers (Task 5)
# ---------------------------------------------------------------------------
ACTIVE_PROVISIONING_DBS: set[str] = set()

def resolve_tenant_db_and_role(tenant_id: str) -> tuple[str, str]:
    """Task 5: Resolves standard (db_name, db_user) pair for any tenant_id (t_<hex> or legacy tenant-<name>)"""
    clean = tenant_id.strip()
    if clean.startswith("t_"):
        db_name = clean
        role_hash = clean.removeprefix("t_")[:12]
        db_user = f"usr_{role_hash}"
    else:
        clean_id = clean.removeprefix("tenant-").removeprefix("tenant_").replace("-", "_")
        if database_exists(clean):
            db_name = clean
            role_hash = clean.removeprefix("t_")[:12] if clean.startswith("t_") else hashlib.md5(clean.encode("utf-8")).hexdigest()[:12]
            db_user = f"usr_{role_hash}"
        elif database_exists(f"tenant_{clean_id}"):
            db_name = f"tenant_{clean_id}"
            role_hash = hashlib.md5(clean.encode("utf-8")).hexdigest()[:12]
            db_user = f"usr_{role_hash}"
        else:
            db_name = f"tenant_{clean_id}"
            role_hash = hashlib.md5(clean.encode("utf-8")).hexdigest()[:12]
            db_user = f"usr_{role_hash}"
    return db_name, db_user

def reconcile_orphaned_resources():
    """Task 5: Drops orphaned tenant_* / t_* databases and usr_* roles with no matching container or active provisioning job"""
    try:
        from app.docker_service import get_docker_client
        docker_client = get_docker_client()
        containers = docker_client.containers.list(all=True)
        active_container_names = {c.name for c in containers}

        conn = get_superuser_connection()
        try:
            with conn.cursor() as cur:
                # 1. Find all tenant databases
                cur.execute("""
                    SELECT datname FROM pg_database
                    WHERE datistemplate = false
                      AND (datname LIKE 'tenant\_%' ESCAPE '\\' OR datname LIKE 't\_%' ESCAPE '\\');
                """)
                tenant_dbs = [row[0] for row in cur.fetchall()]

                for db in tenant_dbs:
                    if db in ACTIVE_PROVISIONING_DBS:
                        continue
                    cnt_name1 = f"tenant-{db}"
                    cnt_name2 = f"tenant-{db.removeprefix('tenant_')}"
                    if cnt_name1 not in active_container_names and cnt_name2 not in active_container_names:
                        role = f"usr_{db.removeprefix('t_')[:12]}" if db.startswith("t_") else f"usr_{hashlib.md5(db.encode('utf-8')).hexdigest()[:12]}"
                        try:
                            drop_database(target_db=db, target_user=role)
                            print(f"[RECONCILIATION] Dropped orphaned database {db} and role {role}")
                        except Exception as err:
                            print(f"[RECONCILIATION] Error dropping {db}: {err}")

                # 2. Find orphaned usr_* roles with no database
                cur.execute("""
                    SELECT rolname FROM pg_roles WHERE rolname LIKE 'usr_%';
                """)
                roles = [row[0] for row in cur.fetchall()]
                for role in roles:
                    cur.execute(
                        """
                        SELECT 1 FROM pg_database
                        WHERE datistemplate = false
                          AND (datname LIKE 'tenant\_%%' ESCAPE '\\' OR datname LIKE 't\_%%' ESCAPE '\\')
                          AND (
                              datdba = (SELECT oid FROM pg_roles WHERE rolname = %s)
                              OR has_database_privilege(%s, datname, 'CONNECT')
                          );
                        """,
                        (role, role),
                    )
                    if not cur.fetchone():
                        try:
                            cur.execute(f'DROP ROLE IF EXISTS "{role}";')
                            print(f"[RECONCILIATION] Dropped orphaned role {role}")
                        except Exception:
                            pass
        finally:
            conn.close()
    except Exception as e:
        print(f"[RECONCILIATION] Skipped or failed: {e}")

@app.on_event("startup")
def startup_event():
    reconcile_orphaned_resources()

@app.get("/tenants/{tenant_id}/audit-users", dependencies=[Depends(verify_agent_auth)])
def audit_tenant_users(tenant_id: str):
    """Out-of-band authoritative SQL count of active non-share users in tenant database"""
    db_name, _ = resolve_tenant_db_and_role(tenant_id)
    try:
        count = count_active_tenant_users(db_name)
        return {
            "tenant_id": tenant_id,
            "db_name": db_name,
            "active_users": count,
            "active_internal_users": count,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to audit tenant users: {str(e)}")

AGENT_JOBS: dict[str, dict] = {}

@app.get("/jobs/{job_id}", response_model=JobStatusResponse, dependencies=[Depends(verify_agent_auth)])
def get_job_status(job_id: str):
    job = AGENT_JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return JobStatusResponse(
        job_id=job_id,
        action=job.get("action", "unknown"),
        status=job.get("status", "unknown"),
        tenant_id=job.get("tenant_id", "unknown"),
        error=job.get("error"),
        result=job.get("result"),
    )

def _wait_for_traefik_tls(hostname: str, timeout_seconds: int = 45) -> bool:
    """Trigger and wait for Traefik HTTP-01 ACME certificate issuance before returning running."""
    ctx = ssl.create_default_context()
    deadline = time.monotonic() + timeout_seconds
    last_err = None
    while time.monotonic() < deadline:
        try:
            with socket.create_connection(("traefik", 443), timeout=5) as sock:
                with ctx.wrap_socket(sock, server_hostname=hostname):
                    return True
        except Exception as e:
            last_err = e
            time.sleep(2)
    _logger.warning("TLS certificate for %s not yet verified after %ss: %s", hostname, timeout_seconds, last_err)
    return False


@app.post("/tenants", response_model=TenantResponse, dependencies=[Depends(verify_agent_auth)])
def create_tenant(req: TenantCreateRequest):
    import secrets
    subdomain = req.subdomain
    tenant_id = req.tenant_id
    db_name, db_user = resolve_tenant_db_and_role(tenant_id)
    ACTIVE_PROVISIONING_DBS.add(db_name)
    # Fix C4: Dedicated random PostgreSQL role password (hex prevents leading hyphens from confusing CLI parsers)
    db_password = secrets.token_hex(16)
    template_db = req.template_db or settings.DEFAULT_TEMPLATE_DB

    # 0. Safety Guard: Prevent overwriting an existing tenant (running or suspended) unless force_recreate is explicitly True
    if not req.force_recreate:
        db_exists = database_exists(db_name)
        cnt_exists = tenant_container_exists(tenant_id)
        if db_exists or cnt_exists:
            reasons = []
            if db_exists:
                reasons.append(f"database '{db_name}' exists")
            if cnt_exists:
                reasons.append(f"container '{tenant_id}' exists")
            raise HTTPException(
                status_code=409,
                detail=f"Conflict: Tenant already exists ({', '.join(reasons)}). Re-provisioning without force_recreate=true is blocked to protect data integrity.",
            )

    # Clean up any existing container first to ensure zero open connections to db_name
    try:
        delete_tenant_container(tenant_id)
    except Exception:
        pass

    # 0b. Pre-flight: verify template database exists dynamically & plan entitlement
    if not database_exists(template_db):
        raise HTTPException(status_code=400, detail=f"Template database '{template_db}' does not exist.")
    if req.plan_code and req.modules:
        ent_errors = validate_plan_entitlement(req.plan_code, req.modules)
        if ent_errors:
            ACTIVE_PROVISIONING_DBS.discard(db_name)
            raise HTTPException(status_code=403, detail=f"Plan entitlement validation failed: {'; '.join(ent_errors)}")

    # 1. Clone PostgreSQL Database
    try:
        clone_database(
            template_db=template_db,
            target_db=db_name,
            target_user=db_user,
            target_password=db_password,
        )
        # Fix High 2: Unconditionally seed tenant database configuration & admin account
        seed_tenant_database(
            target_db=db_name,
            tenant_id=tenant_id,
            subdomain=subdomain,
            company_name=req.company_name,
            sso_secret=req.sso_secret or "",
            max_users=req.max_users,
            admin_name=req.admin_name,
            admin_email=req.admin_email,
            admin_password=req.admin_password or secrets.token_urlsafe(16),
            expiry_date=req.expiry_date,
            master_url=req.master_url,
        )
    except Exception as e:
        # Rollback cloned database and role on cloning or seeding failure
        try:
            drop_database(target_db=db_name, target_user=db_user)
        except Exception:
            pass
        raise HTTPException(status_code=500, detail=f"Database provisioning failed: {str(e)}")

    # 1b. Pre-flight module validation against cloned template DB BEFORE starting any container
    if req.modules:
        mod_errors = validate_modules_in_db(db_name, req.modules, available_addons=get_available_tenant_addons())
        if mod_errors:
            try:
                drop_database(target_db=db_name, target_user=db_user)
            except Exception:
                pass
            ACTIVE_PROVISIONING_DBS.discard(db_name)
            raise HTTPException(status_code=400, detail=f"Module pre-flight validation failed: {'; '.join(mod_errors)}")

    # 2. Install Plan Modules (one-off higher-memory CLI superuser container, semaphore-capped),
    #    then demote uid=2 as the final DB step, then start the 512m runtime web container.
    try:
        install_tenant_modules(
            tenant_id=tenant_id,
            db_name=db_name,
            db_user=db_user,
            db_password=db_password,
            modules=req.modules,
            cpu_limit=req.cpu_limit,
            sso_secret=req.sso_secret or "",
            template_db=template_db,
        )
        demote_tenant_admin(target_db=db_name)
        container = create_tenant_container(
            tenant_id=tenant_id,
            subdomain=subdomain,
            db_name=db_name,
            db_user=db_user,
            db_password=db_password,
            modules=req.modules,
            memory_limit=req.memory_limit,
            cpu_limit=req.cpu_limit,
            sso_secret=req.sso_secret or "",
        )
    except Exception as e:
        # Rollback database and container on container failure
        try:
            drop_database(target_db=db_name, target_user=db_user)
        except Exception:
            pass
        try:
            delete_tenant_container(tenant_id)
        except Exception:
            pass
        raise HTTPException(status_code=500, detail=f"Container provisioning failed: {str(e)}")
    finally:
        ACTIVE_PROVISIONING_DBS.discard(db_name)

    proto = "http" if settings.BASE_DOMAIN == "localhost" else "https"
    if settings.BASE_DOMAIN != "localhost":
        _wait_for_traefik_tls(f"{subdomain}.{settings.BASE_DOMAIN}")
    url = f"{proto}://{subdomain}.{settings.BASE_DOMAIN}"
    job_id = secrets.token_hex(16)
    AGENT_JOBS[job_id] = {
        "status": "done",
        "action": "create",
        "tenant_id": tenant_id,
        "result": {
            "container_id": container.id,
            "url": url,
            "db_name": db_name,
        },
    }

    return TenantResponse(
        tenant_id=tenant_id,
        container_id=container.id,
        container_name=container.name,
        subdomain=subdomain,
        url=url,
        db_name=db_name,
        status="running",
        message="Tenant container and database provisioned successfully",
    )

@app.post("/tenants/{tenant_id}/suspend", response_model=TenantActionResponse, dependencies=[Depends(verify_agent_auth)])
def suspend_tenant(tenant_id: str):
    db_name, _ = resolve_tenant_db_and_role(tenant_id)
    try:
        suspend_tenant_container(tenant_id)
        try:
            update_tenant_status(db_name, "suspended")
        except Exception:
            pass
        return TenantActionResponse(
            tenant_id=tenant_id,
            action="suspend",
            status="suspended",
            message="Tenant container stopped and bridge status set to suspended",
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to suspend tenant: {str(e)}")

@app.post("/tenants/{tenant_id}/resume", response_model=TenantActionResponse, dependencies=[Depends(verify_agent_auth)])
def resume_tenant(tenant_id: str, req: TenantResumeRequest = None):
    db_name, _ = resolve_tenant_db_and_role(tenant_id)
    try:
        resume_tenant_container(tenant_id)
        expiry_date = req.expiry_date if req else None
        update_tenant_status(db_name, "running", expiry_date=expiry_date)
        return TenantActionResponse(
            tenant_id=tenant_id,
            action="resume",
            status="running",
            message="Tenant container started and bridge status set to running",
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to resume tenant: {str(e)}")

@app.post("/tenants/{tenant_id}/expiry", response_model=TenantActionResponse, dependencies=[Depends(verify_agent_auth)])
def set_tenant_expiry(tenant_id: str, req: TenantExpiryRequest):
    db_name, _ = resolve_tenant_db_and_role(tenant_id)
    try:
        update_tenant_expiry(db_name, req.expiry_date)
        return TenantActionResponse(
            tenant_id=tenant_id,
            action="expiry",
            status="updated",
            message=f"Tenant expiry date updated to {req.expiry_date}",
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to update tenant expiry: {str(e)}")

def _prune_old_backups(backup_dir: str, db_name: str, keep: int) -> int:
    """Keeps the newest `keep` .dump and _filestore.tar.gz files for `db_name` and removes older ones."""
    if keep <= 0 or not os.path.isdir(backup_dir):
        return 0
    removed = 0
    for suffix in (".dump", "_filestore.tar.gz"):
        prefix = f"{db_name}_"
        matches = sorted(
            [f for f in os.listdir(backup_dir) if f.startswith(prefix) and f.endswith(suffix)],
            reverse=True,
        )
        for old_file in matches[keep:]:
            try:
                os.remove(os.path.join(backup_dir, old_file))
                removed += 1
            except OSError:
                pass
    return removed


@app.post("/tenants/{tenant_id}/backup", response_model=TenantActionResponse, dependencies=[Depends(verify_agent_auth)])
def backup_tenant(tenant_id: str):
    db_name, _ = resolve_tenant_db_and_role(tenant_id)
    if not database_exists(db_name):
        raise HTTPException(status_code=404, detail=f"Tenant database not found for '{tenant_id}'")

    backup_dir = BACKUP_DIR
    os.makedirs(backup_dir, exist_ok=True)
    ts = int(time.time())
    db_file = f"{backup_dir}/{db_name}_{ts}.dump"
    tar_name = f"{db_name}_{ts}_filestore.tar.gz"

    try:
        # 1. PostgreSQL custom compressed dump
        backup_database(target_db=db_name, backup_path=db_file)
        # 2. Filestore archive (Fix H5)
        backup_filestore(tenant_id=tenant_id, db_name=db_name, tar_name=tar_name)
        # 3. Retention pruning
        pruned = _prune_old_backups(backup_dir, db_name, settings.BACKUP_RETENTION_COUNT)
        return TenantActionResponse(
            tenant_id=tenant_id,
            action="backup",
            status="done",
            message=f"Full backup complete: DB ({db_file}) and Filestore ({tar_name}), pruned {pruned} old file(s)",
        )
    except Exception as e:
        if os.path.exists(db_file) and os.path.getsize(db_file) == 0:
            try:
                os.remove(db_file)
            except Exception:
                pass
        raise HTTPException(status_code=500, detail=f"Backup failed: {str(e)}")

@app.post("/tenants/{tenant_id}/restore", response_model=TenantActionResponse, dependencies=[Depends(verify_agent_auth)])
def restore_tenant(tenant_id: str):
    db_name, db_user = resolve_tenant_db_and_role(tenant_id)
    backup_dir = BACKUP_DIR

    dumps = sorted([f for f in os.listdir(backup_dir) if f.startswith(db_name) and f.endswith(".dump")], reverse=True)
    if not dumps:
        raise HTTPException(status_code=404, detail=f"No backup dump found for tenant '{tenant_id}' in {backup_dir}")
    latest_dump = os.path.join(backup_dir, dumps[0])

    tars = sorted([f for f in os.listdir(backup_dir) if f.startswith(db_name) and f.endswith("_filestore.tar.gz")], reverse=True)
    latest_tar = tars[0] if tars else None

    try:
        # Task 4: restore_database with target_user ownership transfer & privileges
        restore_database(target_db=db_name, dump_path=latest_dump, target_user=db_user)
        if latest_tar:
            restore_filestore(tenant_id=tenant_id, db_name=db_name, tar_name=latest_tar)
        restart_tenant_container(tenant_id=tenant_id)
        return TenantActionResponse(
            tenant_id=tenant_id,
            action="restore",
            status="done",
            message=f"Restored DB from {dumps[0]} and filestore from {latest_tar or 'none'}",
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Restore failed: {str(e)}")

@app.get("/tenants/{tenant_id}/status", dependencies=[Depends(verify_agent_auth)])
def get_tenant_status(tenant_id: str):
    exists = tenant_container_exists(tenant_id)
    running = is_tenant_container_running(tenant_id) if exists else False
    return {
        "tenant_id": tenant_id,
        "container_exists": exists,
        "container_running": running,
        "status": "running" if running else ("stopped" if exists else "missing"),
    }


@app.post("/tenants/{tenant_id}/restart", response_model=TenantActionResponse, dependencies=[Depends(verify_agent_auth)])
def restart_tenant(tenant_id: str):
    try:
        restart_tenant_container(tenant_id=tenant_id)
        return TenantActionResponse(
            tenant_id=tenant_id,
            action="restart",
            status="running",
            message="Tenant container restarted successfully",
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Restart failed: {str(e)}")

@app.delete("/tenants/{tenant_id}", response_model=TenantActionResponse, dependencies=[Depends(verify_agent_auth)])
def delete_tenant(tenant_id: str):
    # Task 5: Correctly resolve db_name and db_user for t_<hex> and legacy tenant IDs
    db_name, db_user = resolve_tenant_db_and_role(tenant_id)

    # 1. Stop and remove Docker container and its per-tenant network
    try:
        delete_tenant_container(tenant_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to delete container: {str(e)}")

    # 2. Drop PostgreSQL Database and Role
    try:
        drop_database(target_db=db_name, target_user=db_user)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to drop database: {str(e)}")

    return TenantActionResponse(
        tenant_id=tenant_id,
        action="delete",
        status="deleted",
        message="Tenant container, network, database, and role successfully deleted",
    )
