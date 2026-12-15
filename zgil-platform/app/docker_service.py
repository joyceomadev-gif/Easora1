import logging
import threading
import docker
from docker.errors import NotFound, APIError
from app.config import settings

_logger = logging.getLogger("uvicorn.error")

INSTALL_SEMAPHORE = threading.BoundedSemaphore(settings.MAX_CONCURRENT_INSTALLS)
_install_counter_lock = threading.Lock()
_active_installs = 0
_peak_installs = 0
_available_addons_cache: set[str] | None = None
_available_addons_lock = threading.Lock()


def get_available_tenant_addons() -> set[str] | None:
    """Inspects the tenant image once to discover addon directories available on disk."""
    global _available_addons_cache
    with _available_addons_lock:
        if _available_addons_cache is not None:
            return _available_addons_cache
        try:
            client = get_docker_client()
            out = client.containers.run(
                image=settings.ODOO_IMAGE,
                command=(
                    "sh -c 'for d in /usr/lib/python3/dist-packages/odoo/addons "
                    "/opt/odoo/addons/shared /opt/odoo/addons/third_party /opt/odoo/addons/customers; do "
                    "[ -d \"$d\" ] && ls -1 \"$d\"; done'"
                ),
                remove=True,
                stderr=False,
            )
            addons = {line.strip() for line in out.decode("utf-8", errors="ignore").splitlines() if line.strip()}
            if addons:
                _available_addons_cache = addons
                return _available_addons_cache
        except Exception as e:
            _logger.warning("Could not inspect available tenant addons in %s: %s", settings.ODOO_IMAGE, e)
        return None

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


def get_tenant_db_env(tenant_id: str) -> tuple[str, str]:
    """Reads PGUSER and PGPASSWORD from an existing tenant container's environment."""
    client = get_docker_client()
    container_name = get_tenant_container_name(tenant_id)
    container = client.containers.get(container_name)
    env_list = container.attrs.get("Config", {}).get("Env", [])
    env_map = {}
    for item in env_list:
        if "=" in item:
            k, v = item.split("=", 1)
            env_map[k] = v
    db_user = env_map.get("PGUSER") or env_map.get("USER")
    db_password = env_map.get("PGPASSWORD") or env_map.get("PASSWORD")
    if not db_user or not db_password:
        raise RuntimeError(f"Could not resolve DB credentials from container '{container_name}'.")
    return db_user, db_password

def get_tenant_network_name(tenant_id: str) -> str:
    clean = get_clean_tenant_id(tenant_id).replace("-", "_")
    return f"saas_tenant_{clean}_net"

def get_backup_volume_name() -> str:
    client = get_docker_client()
    try:
        agent_cnt = client.containers.get("saas-agent")
        for mount in agent_cnt.attrs.get("Mounts", []):
            if mount.get("Destination") in ("/backups", "/var/lib/odoo/backups") and mount.get("Type") == "volume":
                return mount.get("Name")
    except Exception:
        pass
    for vol in client.volumes.list():
        if vol.name == "odoo-backups" or vol.name.endswith("_odoo-backups"):
            return vol.name
    return "odoo-backups"

def ensure_tenant_network(tenant_id: str) -> str:
    """Task 1: Creates an isolated per-tenant bridge network and connects saas-master-db and saas-traefik"""
    client = get_docker_client()
    net_name = get_tenant_network_name(tenant_id)
    try:
        net = client.networks.get(net_name)
    except NotFound:
        net = client.networks.create(
            net_name,
            driver="bridge",
            check_duplicate=True,
        )

    # Attach saas-master-db and saas-traefik to the isolated tenant network
    services_to_attach = [
        ("saas-master-db", ["db", "saas-master-db"]),
        ("saas-traefik", ["saas-traefik", "traefik"]),
    ]
    for svc_name, aliases in services_to_attach:
        try:
            cnt = client.containers.get(svc_name)
            cnt_nets = cnt.attrs.get("NetworkSettings", {}).get("Networks", {})
            if net_name not in cnt_nets:
                net.connect(cnt, aliases=aliases)
        except Exception as e:
            logger.warning("Could not attach %s to tenant network %s: %s", svc_name, net_name, e)

    return net_name

def cleanup_tenant_network(tenant_id: str):
    """Task 1: Disconnects shared services and removes the per-tenant bridge network"""
    client = get_docker_client()
    net_name = get_tenant_network_name(tenant_id)
    try:
        net = client.networks.get(net_name)
        for svc_name in ["saas-master-db", "saas-traefik"]:
            try:
                cnt = client.containers.get(svc_name)
                net.disconnect(cnt, force=True)
            except Exception:
                pass
        net.remove()
    except NotFound:
        pass
    except Exception as e:
        logger.warning("Could not remove tenant network %s: %s", net_name, e)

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

def resolve_host_addon_mounts(client, tenant_id: str = "") -> dict:
    """Discovers host paths for shared and customer addons to mount into tenant containers with strict per-tenant scoping"""
    import os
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

    # Fix: Prevent cross-customer addon exposure. Only mount tenant-specific customer folder if present.
    if customers_src and tenant_id:
        clean_id = get_clean_tenant_id(tenant_id)
        tenant_addon_dir = os.path.join(customers_src, clean_id)
        if os.path.isdir(tenant_addon_dir):
            mounts[tenant_addon_dir] = {"bind": "/opt/odoo/addons/customers", "mode": "ro"}

    return mounts

def install_tenant_modules(
    tenant_id: str,
    db_name: str,
    db_user: str,
    db_password: str,
    modules: list[str] = None,
    cpu_limit: float = 0.5,
    sso_secret: str = "",
    template_db: str = "easorar_template_base",
):
    """Copies template filestore and installs plan modules in a higher-memory one-off CLI superuser container."""
    global _active_installs, _peak_installs
    client = get_docker_client()
    tenant_net = ensure_tenant_network(tenant_id)
    filestore_vol = get_tenant_filestore_vol(tenant_id)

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
        "SAAS_SSO_SECRET": sso_secret or "",
    }
    volumes = {
        filestore_vol: {"bind": "/var/lib/odoo", "mode": "rw"},
    }
    if settings.DEV_MODE:
        addon_mounts = resolve_host_addon_mounts(client, tenant_id=tenant_id)
        volumes.update(addon_mounts)

    # Clone template filestore into tenant filestore
    src_fs = template_db or "easorar_template_base"
    try:
        client.containers.run(
            image="alpine:3.20",
            volumes={
                "odoo-filestore": {"bind": "/src", "mode": "ro"},
                filestore_vol: {"bind": "/dst", "mode": "rw"},
            },
            command=(
                f"sh -c 'mkdir -p /dst/filestore/{db_name} && "
                f"if [ -d /src/filestore/{src_fs} ]; then cp -rn /src/filestore/{src_fs}/* /dst/filestore/{db_name}/; "
                f"elif [ -d /src/filestore/easorar_template_base ]; then cp -rn /src/filestore/easorar_template_base/* /dst/filestore/{db_name}/; fi && "
                f"chown -R 100:101 /dst && chmod -R 775 /dst'"
            ),
            remove=True,
        )
    except Exception:
        pass

    if not modules:
        return

    base_mods = {"base", "web", "zgil_theme", "saas_client"}
    # Verify core platform modules are actually installed in the cloned template DB
    import psycopg2
    _conn = psycopg2.connect(
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        user=settings.DB_SUPERUSER,
        password=settings.DB_SUPERUSER_PASSWORD,
        dbname=db_name,
        connect_timeout=5,
    )
    try:
        with _conn.cursor() as _cur:
            _cur.execute(
                "SELECT name, state FROM ir_module_module WHERE name = ANY(%s);",
                (sorted(base_mods),),
            )
            _base_states = dict(_cur.fetchall())
    finally:
        _conn.close()
    _missing_base = [m for m in sorted(base_mods) if _base_states.get(m) != "installed"]
    if _missing_base:
        raise RuntimeError(
            f"Template DB '{src_fs}' is missing required base modules: {', '.join(_missing_base)}"
        )

    extra_mods = [m.strip() for m in modules if m and m.strip() not in base_mods]
    if not extra_mods:
        return

    mod_str = ",".join(extra_mods)
    init_cmd = (
        f"odoo --db_host={settings.DB_HOST} --db_port={settings.DB_PORT} "
        f"--db_user={db_user} "
        f"-d {db_name} -i {mod_str} --no-http --stop-after-init --logfile="
    )

    with INSTALL_SEMAPHORE:
        with _install_counter_lock:
            _active_installs += 1
            if _active_installs > _peak_installs:
                _peak_installs = _active_installs
            cur_active = _active_installs
            cur_peak = _peak_installs
        _logger.info(
            "Install semaphore acquired for %s (modules=%s, mem_limit=%s, active=%d/%d, peak=%d)",
            db_name, mod_str, settings.INSTALL_MEMORY_LIMIT, cur_active, settings.MAX_CONCURRENT_INSTALLS, cur_peak,
        )
        install_container = None
        try:
            install_container = client.containers.run(
                image=settings.ODOO_IMAGE,
                network=tenant_net,
                environment=env_vars,
                volumes=volumes,
                command=init_cmd,
                mem_limit=settings.INSTALL_MEMORY_LIMIT,
                memswap_limit=settings.INSTALL_MEMORY_LIMIT,
                nano_cpus=int(max(cpu_limit, 1.0) * 1e9),
                cap_drop=["ALL"],
                security_opt=["no-new-privileges:true"],
                detach=True,
            )
            try:
                wait_res = install_container.wait(timeout=settings.INSTALL_TIMEOUT_SECONDS)
            except Exception as wait_err:
                raise RuntimeError(
                    f"Install container timed out after {settings.INSTALL_TIMEOUT_SECONDS}s while installing modules '{mod_str}': {wait_err}"
                )
            exit_code = wait_res.get("StatusCode", 1)
            if exit_code != 0:
                logs = install_container.logs(tail=60).decode("utf-8", errors="replace")
                raise RuntimeError(f"Install container exited with code {exit_code}: {logs[-2000:]}")
            # Verify all requested modules actually reached 'installed' state
            # (Odoo CLI -i logs a warning and exits 0 if a module name does not exist).
            import psycopg2
            conn = psycopg2.connect(
                host=settings.DB_HOST,
                port=settings.DB_PORT,
                user=settings.DB_SUPERUSER,
                password=settings.DB_SUPERUSER_PASSWORD,
                dbname=db_name,
                connect_timeout=5,
            )
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT name, state FROM ir_module_module WHERE name = ANY(%s);",
                        (extra_mods,),
                    )
                    states = dict(cur.fetchall())
            finally:
                conn.close()
            not_installed = [m for m in extra_mods if states.get(m) != "installed"]
            if not_installed:
                raise RuntimeError(f"Requested modules failed to install or were not found: {', '.join(not_installed)}")
        except Exception as e:
            raise RuntimeError(f"Failed to install plan modules '{mod_str}': {str(e)}")
        finally:
            if install_container is not None:
                try:
                    install_container.remove(force=True)
                except Exception:
                    pass
            with _install_counter_lock:
                _active_installs -= 1
            _logger.info("Install semaphore released for %s", db_name)


def upgrade_tenant_modules(
    tenant_id: str,
    db_name: str,
    db_user: str,
    db_password: str,
    modules: list[str] = None,
    cpu_limit: float = 0.5,
):
    """Upgrades modules inside a capped one-off CLI container for existing tenants."""
    global _active_installs, _peak_installs
    mod_list = [m.strip() for m in (modules or ["saas_client"]) if m and m.strip()]
    mod_str = ",".join(mod_list) if mod_list else "saas_client"
    client = get_docker_client()
    tenant_net = ensure_tenant_network(tenant_id)
    filestore_vol = get_tenant_filestore_vol(tenant_id)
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
    volumes = {filestore_vol: {"bind": "/var/lib/odoo", "mode": "rw"}}
    if settings.DEV_MODE:
        volumes.update(resolve_host_addon_mounts(client, tenant_id=tenant_id))

    cmd = (
        f"odoo --db_host={settings.DB_HOST} --db_port={settings.DB_PORT} "
        f"--db_user={db_user} -d {db_name} -u {mod_str} --no-http --stop-after-init --logfile="
    )
    with INSTALL_SEMAPHORE:
        with _install_counter_lock:
            _active_installs += 1
            if _active_installs > _peak_installs:
                _peak_installs = _active_installs
        c = None
        try:
            c = client.containers.run(
                image=settings.ODOO_IMAGE,
                network=tenant_net,
                environment=env_vars,
                volumes=volumes,
                command=cmd,
                mem_limit=settings.INSTALL_MEMORY_LIMIT,
                memswap_limit=settings.INSTALL_MEMORY_LIMIT,
                nano_cpus=int(max(cpu_limit, 1.0) * 1e9),
                cap_drop=["ALL"],
                security_opt=["no-new-privileges:true"],
                detach=True,
            )
            try:
                wait_res = c.wait(timeout=settings.INSTALL_TIMEOUT_SECONDS)
            except Exception as wait_err:
                raise RuntimeError(
                    f"Upgrade container timed out after {settings.INSTALL_TIMEOUT_SECONDS}s while upgrading modules '{mod_str}': {wait_err}"
                )
            exit_code = wait_res.get("StatusCode", 1)
            if exit_code != 0:
                logs = c.logs(tail=50).decode("utf-8", errors="replace")
                raise RuntimeError(f"Upgrade container exited with code {exit_code}: {logs[-1500:]}")
        finally:
            if c is not None:
                try:
                    c.remove(force=True)
                except Exception:
                    pass
            with _install_counter_lock:
                _active_installs -= 1


def upgrade_saas_client_module(
    tenant_id: str,
    db_name: str,
    db_user: str,
    db_password: str,
    cpu_limit: float = 0.5,
):
    return upgrade_tenant_modules(
        tenant_id=tenant_id,
        db_name=db_name,
        db_user=db_user,
        db_password=db_password,
        modules=["saas_client"],
        cpu_limit=cpu_limit,
    )


def create_tenant_container(
    tenant_id: str,
    subdomain: str,
    db_name: str,
    db_user: str,
    db_password: str,
    modules: list[str] = None,
    memory_limit: str = "512m",
    cpu_limit: float = 0.5,
    sso_secret: str = "",
):
    client = get_docker_client()
    container_name = get_tenant_container_name(tenant_id)

    # Remove existing container if it exists in failed/stopped state
    try:
        existing = client.containers.get(container_name)
        existing.remove(force=True)
    except NotFound:
        pass

    # Task 1: Ensure dedicated per-tenant bridge network
    tenant_net = ensure_tenant_network(tenant_id)

    # Traefik routing rules
    rule = f"Host(`{subdomain}.{settings.BASE_DOMAIN}`)"
    if settings.BASE_DOMAIN == "localhost":
        rule = f"Host(`{subdomain}.localhost`)"

    use_tls = settings.BASE_DOMAIN != "localhost"
    labels = {
        "traefik.enable": "true",
        "traefik.docker.network": tenant_net,
        f"traefik.http.routers.{container_name}.rule": rule,
        f"traefik.http.routers.{container_name}.entrypoints": "websecure" if use_tls else "web",
        f"traefik.http.services.{container_name}.loadbalancer.server.port": "8069",
        "saas.tenant": "true",
        "saas.tenant_id": tenant_id,
        "saas.subdomain": subdomain,
        "saas.db_name": db_name,
    }
    if use_tls:
        labels[f"traefik.http.routers.{container_name}.tls"] = "true"
        labels[f"traefik.http.routers.{container_name}.tls.certresolver"] = "letsencrypt"

    # Fix C4: Pass tenant isolated credentials and SSO secret via standard libpq and Odoo environment variables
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
        "SAAS_SSO_SECRET": sso_secret or "",
    }

    # Dedicated filestore volume (plus host mounts if DEV_MODE)
    filestore_vol = get_tenant_filestore_vol(tenant_id)
    volumes = {
        filestore_vol: {"bind": "/var/lib/odoo", "mode": "rw"},
    }
    if settings.DEV_MODE:
        addon_mounts = resolve_host_addon_mounts(client, tenant_id=tenant_id)
        volumes.update(addon_mounts)

    nano_cpus = int(cpu_limit * 1e9)

    # Align Odoo's internal memory limits with the container's per-plan memory_limit
    mem_str = (memory_limit or "512m").strip().lower()
    if mem_str.endswith("g"):
        mem_bytes = int(float(mem_str[:-1]) * 1024 * 1024 * 1024)
    elif mem_str.endswith("m"):
        mem_bytes = int(float(mem_str[:-1]) * 1024 * 1024)
    else:
        mem_bytes = int(mem_str)
    limit_memory_soft = int(mem_bytes * 0.75)
    limit_memory_hard = int(mem_bytes * 0.9375)

    # Command enforces isolated database and db-filter, using tenant credentials (password passed securely via environment)
    cmd = (
        f"odoo --db_host={settings.DB_HOST} --db_port={settings.DB_PORT} "
        f"--db_user={db_user} "
        f"-d {db_name} --db-filter=^{db_name}$ "
        f"--load=base,web,zgil_theme,saas_client "
        f"--limit-memory-soft={limit_memory_soft} "
        f"--limit-memory-hard={limit_memory_hard}"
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
        network=tenant_net,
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

    # 3. Clean up per-tenant bridge network (Task 1)
    cleanup_tenant_network(tenant_id)

    return True

def backup_filestore(tenant_id: str, db_name: str, tar_name: str):
    """Task 4 / Fix H5: Archives tenant filestore volume into resolved odoo-backups volume"""
    client = get_docker_client()
    filestore_vol = get_tenant_filestore_vol(tenant_id)
    backup_vol = get_backup_volume_name()
    try:
        client.containers.run(
            image="alpine:3.20",
            volumes={
                filestore_vol: {"bind": "/data", "mode": "ro"},
                backup_vol: {"bind": "/backups", "mode": "rw"},
            },
            command=f"sh -c 'mkdir -p /backups && if [ -d /data/filestore/{db_name} ]; then tar -czf /backups/{tar_name} -C /data/filestore {db_name}; else tar -czf /backups/{tar_name} --files-from /dev/null; fi'",
            remove=True,
        )
        return True
    except Exception as e:
        raise RuntimeError(f"Filestore backup failed: {str(e)}")

def restore_filestore(tenant_id: str, db_name: str, tar_name: str):
    """Task 4: Restores tenant filestore from resolved odoo-backups volume into tenant's filestore volume"""
    client = get_docker_client()
    filestore_vol = get_tenant_filestore_vol(tenant_id)
    backup_vol = get_backup_volume_name()
    try:
        client.containers.run(
            image="alpine:3.20",
            volumes={
                filestore_vol: {"bind": "/data", "mode": "rw"},
                backup_vol: {"bind": "/backups", "mode": "ro"},
            },
            command=f"sh -c 'mkdir -p /data/filestore/{db_name} && if [ -f /backups/{tar_name} ]; then tar -xzf /backups/{tar_name} -C /data/filestore; fi'",
            remove=True,
        )
        return True
    except Exception as e:
        raise RuntimeError(f"Filestore restore failed: {str(e)}")

def restart_tenant_container(tenant_id: str):
    """Restarts tenant Odoo container and waits for ready status"""
    client = get_docker_client()
    container_name = get_tenant_container_name(tenant_id)
    try:
        container = client.containers.get(container_name)
    except docker.errors.NotFound:
        # Fallback to direct name lookup
        clean = get_clean_tenant_id(tenant_id)
        containers = client.containers.list(all=True, filters={"name": clean})
        if containers:
            container = containers[0]
        else:
            raise RuntimeError(f"Tenant container '{container_name}' not found.")
    container.restart(timeout=10)
    return wait_for_container_ready(container, timeout=25)
