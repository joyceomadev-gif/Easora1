import docker
from docker.errors import NotFound, APIError
from app.config import settings

def get_docker_client():
    return docker.from_env()

def check_docker_health() -> bool:
    try:
        client = get_docker_client()
        client.ping()
        return True
    except Exception:
        return False

def count_tenant_containers() -> tuple[int, int]:
    try:
        client = get_docker_client()
        all_containers = client.containers.list(all=True)
        tenant_containers = [c for c in all_containers if c.name.startswith("tenant-")]
        running_tenants = [c for c in tenant_containers if c.status == "running"]
        return len(running_tenants), len(tenant_containers)
    except Exception:
        return 0, 0

def get_clean_tenant_id(tenant_id: str) -> str:
    clean = tenant_id
    if clean.startswith("tenant-"):
        clean = clean[len("tenant-"):]
    elif clean.startswith("tenant_"):
        clean = clean[len("tenant_"):]
    return clean

def get_tenant_container_name(tenant_id: str) -> str:
    return f"tenant-{get_clean_tenant_id(tenant_id)}"

def is_tenant_container_running(tenant_id: str) -> bool:
    try:
        client = get_docker_client()
        name = get_tenant_container_name(tenant_id)
        c = client.containers.get(name)
        return c.status == "running"
    except Exception:
        return False

def tenant_container_exists(tenant_id: str) -> bool:
    try:
        client = get_docker_client()
        name = get_tenant_container_name(tenant_id)
        client.containers.get(name)
        return True
    except Exception:
        return False

def get_tenant_filestore_vol(tenant_id: str) -> str:
    return f"odoo-tenant-{get_clean_tenant_id(tenant_id)}-filestore"

def resolve_host_addon_mounts(client) -> dict:
    """Discovers host paths for shared and customer addons to mount into tenant containers"""
    mounts = {}
    shared_src = settings.HOST_ADDONS_SHARED
    customers_src = settings.HOST_ADDONS_CUSTOMERS

    # If not explicitly configured via environment, inspect running master containers
    if not shared_src or not customers_src:
        for master_name in ("saas-master-odoo", "odoo-client-a", "taghini-web1-1"):
            try:
                master = client.containers.get(master_name)
                for m in master.attrs.get("Mounts", []):
                    dest = m.get("Destination")
                    src = m.get("Source")
                    if dest == "/opt/odoo/addons/shared" and not shared_src:
                        shared_src = src
                    elif dest == "/opt/odoo/addons/customers" and not customers_src:
                        customers_src = src
                if shared_src and customers_src:
                    break
            except Exception:
                continue

    if shared_src:
        mounts[shared_src] = {"bind": "/opt/odoo/addons/shared", "mode": "ro"}
    if customers_src:
        mounts[customers_src] = {"bind": "/opt/odoo/addons/customers", "mode": "ro"}

    return mounts

def create_tenant_container(
    tenant_id: str,
    subdomain: str,
    db_name: str,
    db_user: str,
    db_password: str,
    modules: list[str] = None,
    memory_limit: str = "512m",
    cpu_limit: float = 0.5,
):
    client = get_docker_client()
    container_name = get_tenant_container_name(tenant_id)

    # Remove existing container if it exists in failed/stopped state
    try:
        existing = client.containers.get(container_name)
        existing.remove(force=True)
    except NotFound:
        pass

    # Traefik routing rules
    rule = f"Host(`{subdomain}.{settings.BASE_DOMAIN}`)"
    if settings.BASE_DOMAIN == "localhost":
        rule = f"Host(`{subdomain}.localhost`)"

    labels = {
        "traefik.enable": "true",
        "traefik.docker.network": settings.DOCKER_NETWORK,
        f"traefik.http.routers.{container_name}.rule": rule,
        f"traefik.http.routers.{container_name}.entrypoints": "web",
        f"traefik.http.services.{container_name}.loadbalancer.server.port": "8069",
        "saas.tenant": "true",
        "saas.tenant_id": tenant_id,
        "saas.subdomain": subdomain,
        "saas.db_name": db_name,
    }

    # Fix C4: Pass tenant isolated credentials via standard libpq and Odoo environment variables
    env_vars = {
        "HOST": settings.DB_HOST,
        "PORT": str(settings.DB_PORT),
        "USER": db_user,
        "PASSWORD": db_password,
        "PGHOST": settings.DB_HOST,
        "PGPORT": str(settings.DB_PORT),
        "PGUSER": db_user,
        "PGPASSWORD": db_password,
        "PGDATABASE": db_name,
        "DB_NAME": db_name,
    }

    # Dedicated filestore volume (plus host mounts if DEV_MODE)
    filestore_vol = get_tenant_filestore_vol(tenant_id)
    volumes = {
        filestore_vol: {"bind": "/var/lib/odoo", "mode": "rw"},
    }
    if settings.DEV_MODE:
        addon_mounts = resolve_host_addon_mounts(client)
        volumes.update(addon_mounts)

    # Fix H6: Clone template filestore into tenant filestore
    try:
        client.containers.run(
            image="alpine:latest",
            volumes={
                "odoo-filestore": {"bind": "/src", "mode": "ro"},
                filestore_vol: {"bind": "/dst", "mode": "rw"},
            },
            command=f"sh -c 'mkdir -p /dst/filestore/{db_name} && if [ -d /src/filestore/odoo_template_base ]; then cp -rn /src/filestore/odoo_template_base/* /dst/filestore/{db_name}/; fi && chown -R 100:101 /dst && chmod -R 775 /dst'",
            remove=True,
        )
    except Exception:
        pass

    # Fix C3: Install plan module bundles on the cloned database before starting web server
    if modules:
        base_mods = {"base", "web", "zgil_theme", "saas_client"}
        extra_mods = [m.strip() for m in modules if m and m.strip() not in base_mods]
        if extra_mods:
            mod_str = ",".join(extra_mods)
            init_cmd = (
                f"odoo --db_host={settings.DB_HOST} --db_port={settings.DB_PORT} "
                f"--db_user={db_user} "
                f"-d {db_name} -i {mod_str} --stop-after-init"
            )
            try:
                client.containers.run(
                    image=settings.ODOO_IMAGE,
                    network=settings.DOCKER_NETWORK,
                    environment=env_vars,
                    volumes=volumes,
                    command=init_cmd,
                    mem_limit=memory_limit,
                    nano_cpus=int(cpu_limit * 1e9),
                    cap_drop=["ALL"],
                    security_opt=["no-new-privileges:true"],
                    remove=True,
                )
            except Exception as e:
                raise RuntimeError(f"Failed to install plan modules '{mod_str}': {str(e)}")

    nano_cpus = int(cpu_limit * 1e9)

    # Command enforces isolated database and db-filter, using tenant credentials (password passed securely via environment)
    cmd = (
        f"odoo --db_host={settings.DB_HOST} --db_port={settings.DB_PORT} "
        f"--db_user={db_user} "
        f"-d {db_name} --db-filter=^{db_name}$ "
        f"--load=base,web,zgil_theme,saas_client"
    )

    # Production Container Hardening:
    # 1. Zero control plane code: Dedicated odoo-tenant:19.0 image (never has saas_master)
    # 2. cap_drop=["ALL"] drops all Linux capabilities
    # 3. cap_add minimal capabilities for odoo process execution
    # 4. security_opt=["no-new-privileges:true"] prevents privilege escalation
    # 5. pids_limit prevents fork-bombs and runaway sub-processes
    container = client.containers.run(
        image=settings.ODOO_IMAGE,
        name=container_name,
        detach=True,
        restart_policy={"Name": "unless-stopped"},
        network=settings.DOCKER_NETWORK,
        environment=env_vars,
        volumes=volumes,
        labels=labels,
        pids_limit=200,
        mem_limit=memory_limit,
        nano_cpus=nano_cpus,
        cap_drop=["ALL"],
        cap_add=["CHOWN", "SETUID", "SETGID", "DAC_OVERRIDE"],
        security_opt=["no-new-privileges:true"],
        command=cmd,
    )

    # Verify container does not crash-loop and reaches healthy running state
    wait_for_container_ready(container, timeout=15)
    return container

def wait_for_container_ready(container, timeout: int = 20) -> bool:
    import time
    start = time.time()
    while time.time() - start < timeout:
        container.reload()
        if container.status not in ("running", "created"):
            cnt_logs = container.logs(tail=50).decode("utf-8", errors="ignore")
            raise RuntimeError(f"Container failed to start, status: {container.status}, logs: {cnt_logs}")
        logs = container.logs(tail=30).decode("utf-8", errors="ignore")
        if "HTTP service (werkzeug) running" in logs or "odoo.service.server: Evented Service running" in logs or "running on 0.0.0.0:8069" in logs:
            return True
        try:
            res = container.exec_run("tail -n 30 /var/log/odoo/odoo.log")
            out = res.output.decode("utf-8", errors="ignore")
            if "HTTP service (werkzeug) running" in out or "Evented Service running" in out or "running on 0.0.0.0:8069" in out:
                return True
        except Exception:
            pass
        time.sleep(1)
    container.reload()
    if container.status != "running":
        cnt_logs = container.logs(tail=50).decode("utf-8", errors="ignore")
        raise RuntimeError(f"Container failed to reach running status: {container.status}, logs: {cnt_logs}")
    return True

def suspend_tenant_container(tenant_id: str):
    client = get_docker_client()
    container_name = get_tenant_container_name(tenant_id)
    container = client.containers.get(container_name)
    container.stop()
    return True

def resume_tenant_container(tenant_id: str):
    client = get_docker_client()
    container_name = get_tenant_container_name(tenant_id)
    container = client.containers.get(container_name)
    container.start()
    return True

def delete_tenant_container(tenant_id: str):
    client = get_docker_client()
    container_name = get_tenant_container_name(tenant_id)
    filestore_vol = get_tenant_filestore_vol(tenant_id)

    # 1. Remove container
    try:
        container = client.containers.get(container_name)
        container.remove(force=True, v=True)
    except NotFound:
        pass

    # 2. Clean up named filestore volume (Fix Medium leak)
    try:
        vol = client.volumes.get(filestore_vol)
        vol.remove(force=True)
    except Exception:
        pass

    return True

def backup_filestore(tenant_id: str, db_name: str, tar_name: str):
    """Fix H5: Archives tenant filestore volume into persistent odoo-backups volume"""
    client = get_docker_client()
    filestore_vol = get_tenant_filestore_vol(tenant_id)
    try:
        client.containers.run(
            image="alpine:latest",
            volumes={
                filestore_vol: {"bind": "/data", "mode": "ro"},
                "odoo-backups": {"bind": "/backups", "mode": "rw"},
            },
            command=f"sh -c 'mkdir -p /backups && if [ -d /data/filestore/{db_name} ]; then tar -czf /backups/{tar_name} -C /data/filestore {db_name}; else tar -czf /backups/{tar_name} --files-from /dev/null; fi'",
            remove=True,
        )
        return True
    except Exception as e:
        raise RuntimeError(f"Filestore backup failed: {str(e)}")
