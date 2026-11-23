import hmac
import hashlib
import time
import os
from fastapi import FastAPI, HTTPException, Request, Header, Depends
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.schemas import (
    TenantCreateRequest,
    TenantResumeRequest,
    TenantExpiryRequest,
    TenantResponse,
    TenantActionResponse,
    JobStatusResponse,
    HealthResponse,
)
import sqlite3
from app.db_service import (
    check_postgres_health,
    database_exists,
    clone_database,
    seed_tenant_database,
    update_tenant_status,
    update_tenant_expiry,
    drop_database,
    backup_database,
    count_active_tenant_users,
    harden_postgres_cluster,
)
from app.docker_service import (
    check_docker_health,
    count_tenant_containers,
    create_tenant_container,
    suspend_tenant_container,
    resume_tenant_container,
    delete_tenant_container,
    is_tenant_container_running,
    tenant_container_exists,
    backup_filestore,
)

app = FastAPI(
    title="Easorar SaaS Provisioning Agent",
    description="Agent service executing Docker & PostgreSQL tenant provisioning for Easorar SaaS Platform",
    version="1.0.0",
)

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
NONCE_DB_PATH = os.getenv("NONCE_DB_PATH", "/var/lib/odoo/backups/nonces.sqlite")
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

@app.get("/tenants/{tenant_id}/audit-users", dependencies=[Depends(verify_agent_auth)])
def audit_tenant_users(tenant_id: str):
    """Out-of-band authoritative SQL count of active non-share users in tenant database"""
    clean_id = tenant_id.removeprefix("tenant-").removeprefix("tenant_").replace("-", "_")
    db_name = f"tenant_{clean_id}"
    try:
        count = count_active_tenant_users(db_name)
        return {
            "tenant_id": tenant_id,
            "db_name": db_name,
            "active_users": count,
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

@app.post("/tenants", response_model=TenantResponse, dependencies=[Depends(verify_agent_auth)])
def create_tenant(req: TenantCreateRequest):
    import secrets
    subdomain = req.subdomain
    tenant_id = req.tenant_id
    # Fix High 3: Avoid double-prefixing tenant_tenant_x
    clean_id = tenant_id.removeprefix("tenant-").removeprefix("tenant_").replace("-", "_")
    db_name = f"tenant_{clean_id}"
    # Fix C2: Non-colliding role using MD5 hash (strictly <= 16 chars)
    role_hash = hashlib.md5(tenant_id.encode("utf-8")).hexdigest()[:12]
    db_user = f"usr_{role_hash}"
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
            sso_secret=req.sso_secret or "",
            max_users=req.max_users,
            admin_name=req.admin_name,
            admin_email=req.admin_email,
            admin_password=req.admin_password,
            expiry_date=req.expiry_date,
            master_url=req.master_url,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database cloning failed: {str(e)}")

    # 2. Spawn Tenant Docker Container
    try:
        container = create_tenant_container(
            tenant_id=tenant_id,
            subdomain=subdomain,
            db_name=db_name,
            db_user=db_user,
            db_password=db_password,
            modules=req.modules,
            memory_limit=req.memory_limit,
            cpu_limit=req.cpu_limit,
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

    url = f"http://{subdomain}.{settings.BASE_DOMAIN}"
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
    clean_id = tenant_id.removeprefix("tenant-").removeprefix("tenant_").replace("-", "_")
    db_name = f"tenant_{clean_id}"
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
    clean_id = tenant_id.removeprefix("tenant-").removeprefix("tenant_").replace("-", "_")
    db_name = f"tenant_{clean_id}"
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
    clean_id = tenant_id.removeprefix("tenant-").removeprefix("tenant_").replace("-", "_")
    db_name = f"tenant_{clean_id}"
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

@app.post("/tenants/{tenant_id}/backup", response_model=TenantActionResponse, dependencies=[Depends(verify_agent_auth)])
def backup_tenant(tenant_id: str):
    clean_id = tenant_id.removeprefix("tenant-").removeprefix("tenant_").replace("-", "_")
    db_name = f"tenant_{clean_id}"
    backup_dir = "/var/lib/odoo/backups"
    os.makedirs(backup_dir, exist_ok=True)
    ts = int(time.time())
    db_file = f"{backup_dir}/{db_name}_{ts}.dump"
    tar_name = f"{db_name}_{ts}_filestore.tar.gz"

    try:
        # 1. PostgreSQL custom compressed dump
        backup_database(target_db=db_name, backup_path=db_file)
        # 2. Filestore archive (Fix H5)
        backup_filestore(tenant_id=tenant_id, db_name=db_name, tar_name=tar_name)
        return TenantActionResponse(
            tenant_id=tenant_id,
            action="backup",
            status="done",
            message=f"Full backup complete: DB ({db_file}) and Filestore ({tar_name})",
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Backup failed: {str(e)}")

@app.delete("/tenants/{tenant_id}", response_model=TenantActionResponse, dependencies=[Depends(verify_agent_auth)])
def delete_tenant(tenant_id: str):
    clean_id = tenant_id.removeprefix("tenant-").removeprefix("tenant_").replace("-", "_")
    db_name = f"tenant_{clean_id}"
    role_hash = hashlib.md5(tenant_id.encode("utf-8")).hexdigest()[:12]
    db_user = f"usr_{role_hash}"

    # 1. Stop and remove Docker container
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
        message="Tenant container, database, and role successfully deleted",
    )
