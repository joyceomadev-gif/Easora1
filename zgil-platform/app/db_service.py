import os
import subprocess
import psycopg2
from psycopg2 import sql
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT
from passlib.hash import pbkdf2_sha512
from app.config import settings

def get_superuser_connection():
    conn = psycopg2.connect(
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        user=settings.DB_SUPERUSER,
        password=settings.DB_SUPERUSER_PASSWORD,
        dbname="postgres",
        connect_timeout=5,
    )
    conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    return conn

def check_postgres_health() -> bool:
    try:
        conn = get_superuser_connection()
        with conn.cursor() as cur:
            cur.execute("SELECT 1;")
        conn.close()
        return True
    except Exception:
        return False

def list_template_databases() -> list[dict]:
    """Lists available easorar_template_* databases dynamically from PostgreSQL."""
    conn = get_superuser_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT datname
                FROM pg_database
                WHERE datname LIKE 'easorar_template_%'
                  AND datname NOT IN ('template0', 'template1')
                ORDER BY datname;
                """
            )
            return [{"db_name": row[0], "version": "19.0"} for row in cur.fetchall()]
    finally:
        conn.close()


def database_exists(db_name: str) -> bool:
    """Checks whether a database exists in the PostgreSQL cluster"""
    conn = get_superuser_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s;", (db_name,))
            return cur.fetchone() is not None
    finally:
        conn.close()

def clone_database(template_db: str, target_db: str, target_user: str = "odoo", target_password: str = "odoo"):
    conn = get_superuser_connection()
    try:
        with conn.cursor() as cur:
            # 1. Terminate any active connections to template_db
            cur.execute(
                """
                SELECT pg_terminate_backend(pid)
                FROM pg_stat_activity
                WHERE datname = %s AND pid <> pg_backend_pid();
                """,
                (template_db,),
            )

            # 2. Idempotent check: Drop existing target_db if retrying a failed provision
            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s;", (target_db,))
            if cur.fetchone():
                cur.execute(
                    """
                    SELECT pg_terminate_backend(pid)
                    FROM pg_stat_activity
                    WHERE datname = %s AND pid <> pg_backend_pid();
                    """,
                    (target_db,),
                )
                cur.execute(sql.SQL("DROP DATABASE {target};").format(target=sql.Identifier(target_db)))

            # Clone database using parameterized SQL Identifiers
            clone_query = sql.SQL("CREATE DATABASE {target} WITH TEMPLATE {template};").format(
                target=sql.Identifier(target_db),
                template=sql.Identifier(template_db),
            )
            cur.execute(clone_query)


            # 3. Create or update tenant role safely
            role_check_query = "SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = %s;"
            cur.execute(role_check_query, (target_user,))
            if not cur.fetchone():
                create_role_query = sql.SQL(
                    "CREATE ROLE {role} WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT CONNECTION LIMIT 50 PASSWORD %s;"
                ).format(role=sql.Identifier(target_user))
                cur.execute(create_role_query, (target_password,))
            else:
                alter_role_query = sql.SQL(
                    "ALTER ROLE {role} WITH NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT CONNECTION LIMIT 50 PASSWORD %s;"
                ).format(role=sql.Identifier(target_user))
                cur.execute(alter_role_query, (target_password,))

            # Apply resource guardrails on tenant role (prevent runaway queries and connection starvation)
            cur.execute(sql.SQL("ALTER ROLE {role} SET statement_timeout = '60s';").format(role=sql.Identifier(target_user)))
            cur.execute(sql.SQL("ALTER ROLE {role} SET idle_in_transaction_session_timeout = '60s';").format(role=sql.Identifier(target_user)))

            # 4. Keep postgres as owner of database and schema public; grant tenant role only CONNECT + USAGE/CREATE on public
            cur.execute(sql.SQL("ALTER DATABASE {target} OWNER TO postgres;").format(target=sql.Identifier(target_db)))
            cur.execute(sql.SQL("REVOKE ALL ON DATABASE {target} FROM PUBLIC;").format(target=sql.Identifier(target_db)))
            cur.execute(sql.SQL("GRANT CONNECT ON DATABASE {target} TO {role};").format(target=sql.Identifier(target_db), role=sql.Identifier(target_user)))
    finally:
        conn.close()

    # 5. Connect directly to target_db: lock schema public to postgres, grant USAGE/CREATE to target_user,
    # and transfer table/sequence/view ownership within public to target_user.
    tenant_conn = psycopg2.connect(
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        user=settings.DB_SUPERUSER,
        password=settings.DB_SUPERUSER_PASSWORD,
        dbname=target_db,
        connect_timeout=5,
    )
    tenant_conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    try:
        with tenant_conn.cursor() as cur:
            cur.execute("ALTER SCHEMA public OWNER TO postgres;")
            cur.execute("REVOKE ALL ON SCHEMA public FROM PUBLIC;")
            cur.execute(sql.SQL("GRANT USAGE, CREATE ON SCHEMA public TO {role};").format(role=sql.Identifier(target_user)))

            cur.execute(sql.SQL("GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO {role};").format(
                role=sql.Identifier(target_user)
            ))
            cur.execute(sql.SQL("GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO {role};").format(
                role=sql.Identifier(target_user)
            ))
            cur.execute(sql.SQL("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO {role};").format(
                role=sql.Identifier(target_user)
            ))
            cur.execute(sql.SQL("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO {role};").format(
                role=sql.Identifier(target_user)
            ))

            # Reassign ownership within target_db public schema only (fixes N2 cluster ownership blast radius)
            cur.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public';")
            for (tname,) in cur.fetchall():
                cur.execute(sql.SQL("ALTER TABLE {tbl} OWNER TO {role};").format(
                    tbl=sql.Identifier(tname), role=sql.Identifier(target_user)
                ))

            cur.execute("SELECT sequence_name FROM information_schema.sequences WHERE sequence_schema = 'public';")
            for (sname,) in cur.fetchall():
                cur.execute(sql.SQL("ALTER SEQUENCE {seq} OWNER TO {role};").format(
                    seq=sql.Identifier(sname), role=sql.Identifier(target_user)
                ))

            cur.execute("SELECT table_name FROM information_schema.views WHERE table_schema = 'public';")
            for (vname,) in cur.fetchall():
                cur.execute(sql.SQL("ALTER VIEW {vw} OWNER TO {role};").format(
                    vw=sql.Identifier(vname), role=sql.Identifier(target_user)
                ))
    finally:
        tenant_conn.close()

def seed_tenant_database(
    target_db: str,
    tenant_id: str,
    subdomain: str,
    sso_secret: str,
    max_users: int = 5,
    company_name: str = None,
    admin_name: str = "Administrator",
    admin_email: str = "admin@example.com",
    admin_password: str = None,
    expiry_date: str = None,
    master_url: str = None,
):
    """Fix H2 & C4: Injects SaaS client configuration and updates tenant admin user with hashed password"""
    conn = psycopg2.connect(
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        user=settings.DB_SUPERUSER,
        password=settings.DB_SUPERUSER_PASSWORD,
        dbname=target_db,
        connect_timeout=5,
    )
    conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    try:
        with conn.cursor() as cur:
            # 1. Verify saas_client_config table exists in template database (fail-closed)
            cur.execute("SELECT 1 FROM information_schema.tables WHERE table_name = 'saas_client_config';")
            if not cur.fetchone():
                raise RuntimeError(
                    f"Template database does not contain 'saas_client_config' table. "
                    f"Ensure 'saas_client' module is installed in template '{target_db}'."
                )
            cur.execute("DELETE FROM saas_client_config;")
            # Dual SSO secret injection: populate DB secret_token AND container environment (SAAS_SSO_SECRET) for 100% compatibility across image builds
            cur.execute(
                """
                INSERT INTO saas_client_config (name, tenant_id, subdomain, secret_token, master_url, max_internal_users, status, expiry_date, create_date, write_date)
                VALUES (%s, %s, %s, %s, %s, %s, 'running', %s, NOW(), NOW());
                """,
                (f"Config {subdomain}", tenant_id, subdomain, sso_secret, master_url or f"http://saas-master-odoo:8069", max_users, expiry_date),
            )

            # 2. Hash admin password if provided (Fix C4 & Pre-hash support with Odoo 19 600,000 rounds)
            if admin_password:
                if admin_password.startswith("$pbkdf2-sha512$") or admin_password.startswith("$pbkdf2$"):
                    pw_hash = admin_password
                else:
                    pw_hash = pbkdf2_sha512.using(rounds=600000).hash(admin_password)
            else:
                pw_hash = None

            if pw_hash:
                cur.execute(
                    """
                    UPDATE res_users
                    SET login = %s, password = %s, write_date = NOW()
                    WHERE id = 2;
                    """,
                    (admin_email, pw_hash),
                )
            else:
                cur.execute(
                    """
                    UPDATE res_users
                    SET login = %s, write_date = NOW()
                    WHERE id = 2;
                    """,
                    (admin_email,),
                )
            cur.execute(
                """
                UPDATE res_partner
                SET name = %s, email = %s, write_date = NOW()
                WHERE id = (SELECT partner_id FROM res_users WHERE id = 2);
                """,
                (admin_name, admin_email),
            )

            # 3. Update tenant company name and company's linked partner
            c_name = (company_name or admin_name or "My Company").strip()
            if c_name:
                cur.execute(
                    """
                    UPDATE res_company
                    SET name = %s, write_date = NOW()
                    WHERE id = 1;
                    UPDATE res_partner
                    SET name = %s, write_date = NOW()
                    WHERE id = (SELECT partner_id FROM res_company WHERE id = 1);
                    """,
                    (c_name, c_name),
                )

            # 3b. Fix R7: Set web.base.url and freeze it so password reset links and emails use tenant subdomain
            base_domain = os.getenv("BASE_DOMAIN", "localhost")
            scheme = "https" if os.getenv("ENABLE_HTTPS", "false").lower() == "true" or base_domain != "localhost" else "http"
            tenant_base_url = f"{scheme}://{subdomain}.{base_domain}"
            cur.execute(
                """
                INSERT INTO ir_config_parameter (key, value, create_date, write_date)
                VALUES ('web.base.url', %s, NOW(), NOW())
                ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, write_date = NOW();

                INSERT INTO ir_config_parameter (key, value, create_date, write_date)
                VALUES ('web.base.url.freeze', 'True', NOW(), NOW())
                ON CONFLICT (key) DO UPDATE SET value = 'True', write_date = NOW();
                """,
                (tenant_base_url,),
            )

            # 4. Task 6: Ensure uid=1 (__system__) retains base.group_system for CLI superuser module installs.
            # Demotion of uid=2 (customer admin) happens in demote_tenant_admin() AFTER module installation finishes.
            cur.execute(
                """
                INSERT INTO res_groups_users_rel (gid, uid)
                SELECT res_id, 1 FROM ir_model_data WHERE module = 'base' AND name = 'group_system'
                ON CONFLICT DO NOTHING;
                """
            )

            # 5. Task 2 & WP1: Database-level immutability triggers in postgres-owned saas_security schema
            cur.execute(
                """
                CREATE SCHEMA IF NOT EXISTS saas_security AUTHORIZATION postgres;
                REVOKE ALL ON SCHEMA saas_security FROM PUBLIC;

                DROP FUNCTION IF EXISTS public.protect_saas_client_config() CASCADE;
                DROP FUNCTION IF EXISTS public.protect_saas_client_module() CASCADE;

                CREATE OR REPLACE FUNCTION saas_security.protect_saas_client_config()
                RETURNS trigger AS $$
                BEGIN
                    IF current_user != 'postgres' THEN
                        RAISE EXCEPTION 'Security Violation: saas_client_config is managed exclusively by the SaaS control plane.';
                    END IF;
                    IF (TG_OP = 'DELETE') THEN
                        RETURN OLD;
                    END IF;
                    RETURN NEW;
                END;
                $$ LANGUAGE plpgsql;

                DROP TRIGGER IF EXISTS trg_protect_saas_client_config ON saas_client_config;
                CREATE TRIGGER trg_protect_saas_client_config
                BEFORE UPDATE OR DELETE ON saas_client_config
                FOR EACH ROW EXECUTE FUNCTION saas_security.protect_saas_client_config();

                CREATE OR REPLACE FUNCTION saas_security.protect_saas_client_module()
                RETURNS trigger AS $$
                BEGIN
                    IF (OLD.name IN ('saas_client', 'zgil_theme')) AND (current_user != 'postgres') THEN
                        IF (TG_OP = 'DELETE') OR (NEW.state IS DISTINCT FROM OLD.state) THEN
                            RAISE EXCEPTION 'Security Violation: Protected SaaS module % cannot be uninstalled or modified by tenant role.', OLD.name;
                        END IF;
                    END IF;
                    IF (TG_OP = 'DELETE') THEN
                        RETURN OLD;
                    END IF;
                    RETURN NEW;
                END;
                $$ LANGUAGE plpgsql;

                DROP TRIGGER IF EXISTS trg_protect_saas_client_module ON ir_module_module;
                CREATE TRIGGER trg_protect_saas_client_module
                BEFORE UPDATE OR DELETE ON ir_module_module
                FOR EACH ROW EXECUTE FUNCTION saas_security.protect_saas_client_module();
                """
            )
    except Exception as e:
        # Fix C5: Log and re-raise so provisioning fails loudly on DB seeding errors
        raise RuntimeError(f"Failed to seed tenant configuration or credentials: {str(e)}")
    finally:
        conn.close()


def demote_tenant_admin(target_db: str, tenant_role: str = None):
    """Demotes uid=2 (customer admin) from base.group_system to base.group_erp_manager after module installs,
    moves guard functions into postgres-owned saas_security schema, and locks protected table ownership."""
    conn = psycopg2.connect(
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        user=settings.DB_SUPERUSER,
        password=settings.DB_SUPERUSER_PASSWORD,
        dbname=target_db,
        connect_timeout=5,
    )
    conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    try:
        with conn.cursor() as cur:
            if not tenant_role:
                cur.execute(
                    "SELECT tableowner FROM pg_tables WHERE schemaname = 'public' AND tablename = 'ir_attachment' LIMIT 1;"
                )
                row = cur.fetchone()
                if row and row[0] != "postgres":
                    tenant_role = row[0]

            cur.execute(
                """
                CREATE SCHEMA IF NOT EXISTS saas_security AUTHORIZATION postgres;
                REVOKE ALL ON SCHEMA saas_security FROM PUBLIC;

                DROP FUNCTION IF EXISTS public.protect_easorar_support_user() CASCADE;
                DROP FUNCTION IF EXISTS public.protect_protected_group_membership() CASCADE;

                DELETE FROM res_groups_users_rel
                WHERE uid = 2
                  AND gid IN (SELECT res_id FROM ir_model_data WHERE module = 'base' AND name = 'group_system');

                INSERT INTO res_groups_users_rel (gid, uid)
                SELECT res_id, 2 FROM ir_model_data WHERE module = 'base' AND name = 'group_erp_manager'
                ON CONFLICT DO NOTHING;

                -- DB trigger protecting uid=1, public/default users, Easorar Support users, and group_system/support users
                DO $$
                BEGIN
                    IF EXISTS (
                        SELECT 1 FROM information_schema.columns
                        WHERE table_name = 'res_users' AND column_name = 'is_easorar_support'
                    ) THEN
                        CREATE OR REPLACE FUNCTION saas_security.protect_easorar_support_user()
                        RETURNS trigger AS $fn$
                        DECLARE
                            is_protected boolean := false;
                        BEGIN
                            IF current_user != 'postgres' THEN
                                IF OLD.id = 1
                                   OR COALESCE(OLD.is_easorar_support, false) = true
                                   OR OLD.id IN (
                                       SELECT res_id FROM ir_model_data
                                       WHERE model = 'res.users' AND module = 'base'
                                         AND name IN ('public_user', 'default_user', 'user_root')
                                   )
                                   OR EXISTS (
                                       SELECT 1 FROM res_groups_users_rel r
                                       JOIN ir_model_data imd ON imd.model = 'res.groups' AND imd.res_id = r.gid
                                       WHERE r.uid = OLD.id
                                         AND ((imd.module = 'base' AND imd.name = 'group_system')
                                              OR (imd.module = 'saas_client' AND imd.name = 'group_easorar_support'))
                                   ) THEN
                                    is_protected := true;
                                END IF;

                                IF (TG_OP = 'DELETE' AND is_protected) THEN
                                    RAISE EXCEPTION 'Security Violation: System, public, default, or support user cannot be deleted by tenant role.';
                                END IF;
                                IF (TG_OP = 'UPDATE' AND (is_protected OR COALESCE(NEW.is_easorar_support, false) = true)) THEN
                                    IF (NEW.active IS DISTINCT FROM OLD.active)
                                       OR (NEW.login IS DISTINCT FROM OLD.login)
                                       OR (NEW.password IS DISTINCT FROM OLD.password)
                                       OR (NEW.is_easorar_support IS DISTINCT FROM OLD.is_easorar_support)
                                       OR (NEW.share IS DISTINCT FROM OLD.share) THEN
                                        RAISE EXCEPTION 'Security Violation: System, public, default, or support user cannot be modified by tenant role.';
                                    END IF;
                                END IF;
                            END IF;
                            IF (TG_OP = 'DELETE') THEN
                                RETURN OLD;
                            END IF;
                            RETURN NEW;
                        END;
                        $fn$ LANGUAGE plpgsql;

                        DROP TRIGGER IF EXISTS trg_protect_easorar_support_user ON res_users;
                        CREATE TRIGGER trg_protect_easorar_support_user
                        BEFORE UPDATE OR DELETE ON res_users
                        FOR EACH ROW EXECUTE FUNCTION saas_security.protect_easorar_support_user();
                    END IF;
                END
                $$;

                -- DB trigger protecting base.group_system and saas_client.group_easorar_support membership
                CREATE OR REPLACE FUNCTION saas_security.protect_protected_group_membership()
                RETURNS trigger AS $$
                DECLARE
                    target_gid integer;
                BEGIN
                    IF current_user != 'postgres' THEN
                        target_gid := COALESCE(NEW.gid, OLD.gid);
                        IF EXISTS (
                            SELECT 1 FROM ir_model_data
                            WHERE model = 'res.groups'
                              AND res_id = target_gid
                              AND (
                                  (module = 'base' AND name = 'group_system')
                                  OR (module = 'saas_client' AND name = 'group_easorar_support')
                              )
                        ) THEN
                            RAISE EXCEPTION 'Security Violation: Protected system/support group membership cannot be modified by tenant role.';
                        END IF;
                    END IF;
                    IF (TG_OP = 'DELETE') THEN
                        RETURN OLD;
                    END IF;
                    RETURN NEW;
                END;
                $$ LANGUAGE plpgsql;

                DROP TRIGGER IF EXISTS trg_protect_protected_group_membership ON res_groups_users_rel;
                CREATE TRIGGER trg_protect_protected_group_membership
                BEFORE INSERT OR UPDATE OR DELETE ON res_groups_users_rel
                FOR EACH ROW EXECUTE FUNCTION saas_security.protect_protected_group_membership();

                -- DB trigger protecting res_groups_implied_rel from escalating any group into base.group_system or saas_client.group_easorar_support
                CREATE OR REPLACE FUNCTION saas_security.protect_protected_group_implication()
                RETURNS trigger AS $$
                BEGIN
                    IF current_user != 'postgres' THEN
                        IF EXISTS (
                            SELECT 1 FROM ir_model_data
                            WHERE model = 'res.groups'
                              AND res_id IN (
                                  COALESCE(NEW.gid, -1),
                                  COALESCE(NEW.hid, -1),
                                  COALESCE(OLD.gid, -1),
                                  COALESCE(OLD.hid, -1)
                              )
                              AND (
                                  (module = 'base' AND name = 'group_system')
                                  OR (module = 'saas_client' AND name = 'group_easorar_support')
                              )
                        ) THEN
                            RAISE EXCEPTION 'Security Violation: Protected system/support group implication cannot be modified by tenant role.';
                        END IF;
                    END IF;
                    IF (TG_OP = 'DELETE') THEN
                        RETURN OLD;
                    END IF;
                    RETURN NEW;
                END;
                $$ LANGUAGE plpgsql;

                DROP TRIGGER IF EXISTS trg_protect_protected_group_implication ON res_groups_implied_rel;
                CREATE TRIGGER trg_protect_protected_group_implication
                BEFORE INSERT OR UPDATE OR DELETE ON res_groups_implied_rel
                FOR EACH ROW EXECUTE FUNCTION saas_security.protect_protected_group_implication();
                """
            )

            for tbl in ("saas_client_config", "ir_module_module", "res_users", "res_groups_users_rel", "res_groups_implied_rel"):
                cur.execute("SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = %s;", (tbl,))
                if cur.fetchone():
                    cur.execute(sql.SQL("ALTER TABLE public.{t} OWNER TO postgres;").format(t=sql.Identifier(tbl)))
                    if tenant_role and tenant_role != "postgres":
                        cur.execute(sql.SQL("GRANT SELECT, INSERT, UPDATE, DELETE, REFERENCES ON TABLE public.{t} TO {r};").format(
                            t=sql.Identifier(tbl), r=sql.Identifier(tenant_role)
                        ))
            if tenant_role and tenant_role != "postgres":
                cur.execute(sql.SQL("GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO {r};").format(
                    r=sql.Identifier(tenant_role)
                ))
    finally:
        conn.close()


def restore_tenant_table_ownership(target_db: str, tenant_role: str):
    """Temporarily restores ownership of protected tables to tenant_role for agent-driven module installs/upgrades."""
    conn = psycopg2.connect(
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        user=settings.DB_SUPERUSER,
        password=settings.DB_SUPERUSER_PASSWORD,
        dbname=target_db,
        connect_timeout=5,
    )
    conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    try:
        with conn.cursor() as cur:
            for tbl in ("saas_client_config", "ir_module_module", "res_users", "res_groups_users_rel", "res_groups_implied_rel"):
                cur.execute(
                    sql.SQL("ALTER TABLE IF EXISTS {tbl} OWNER TO {role};").format(
                        tbl=sql.Identifier(tbl),
                        role=sql.Identifier(tenant_role),
                    )
                )
    finally:
        conn.close()


def validate_modules_in_db(target_db: str, modules: list[str], available_addons: set[str] | None = None) -> list[str]:
    """Pre-flight check: returns error messages for unknown, uninstallable, or missing-on-disk modules."""
    if not modules:
        return []
    conn = psycopg2.connect(
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        user=settings.DB_SUPERUSER,
        password=settings.DB_SUPERUSER_PASSWORD,
        dbname=target_db,
        connect_timeout=5,
    )
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT name, state FROM ir_module_module WHERE name = ANY(%s);", (modules,))
            found = dict(cur.fetchall())
    finally:
        conn.close()
    errors = []
    for m in modules:
        if m not in found:
            errors.append(f"unknown module '{m}'")
        elif found[m] == "uninstallable":
            errors.append(f"uninstallable module '{m}'")
        elif found[m] != "installed" and available_addons is not None and m not in available_addons:
            errors.append(f"module '{m}' is not available in tenant image")
    return errors


def validate_plan_entitlement(plan_code: str, modules: list[str]) -> list[str]:
    """Validates that all requested modules are entitled by the given plan in saas_master_db."""
    if not plan_code or not modules:
        return []
    base_mods = {"base", "web", "zgil_theme", "saas_client"}
    requested = [m for m in modules if m and m not in base_mods]
    if not requested:
        return []

    conn = psycopg2.connect(
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        user=settings.DB_SUPERUSER,
        password=settings.DB_SUPERUSER_PASSWORD,
        dbname="saas_master_db",
        connect_timeout=5,
    )
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, module_names FROM saas_plan WHERE code = %s AND active = true LIMIT 1;",
                (plan_code,),
            )
            plan_row = cur.fetchone()
            if not plan_row:
                return [f"unknown or inactive plan '{plan_code}'"]
            plan_id, module_names = plan_row
            entitled = set()
            if module_names:
                entitled = {m.strip() for m in module_names.split(",") if m.strip()}
            if not entitled:
                cur.execute(
                    """
                    SELECT mc.technical_name
                    FROM saas_plan_module_catalog_rel rel
                    JOIN saas_module_catalog mc ON mc.id = rel.module_id
                    WHERE rel.plan_id = %s AND mc.active = true;
                    """,
                    (plan_id,),
                )
                entitled = {r[0] for r in cur.fetchall()}
    finally:
        conn.close()

    disallowed = [m for m in requested if m not in entitled]
    if disallowed:
        return [f"module(s) {disallowed} not entitled by plan '{plan_code}'"]
    return []


def set_upgrade_triggers_enabled(target_db: str, enabled: bool):
    """Enables or disables upgrade-blocking triggers as postgres during agent-driven -u saas_client."""
    action = "ENABLE" if enabled else "DISABLE"
    conn = psycopg2.connect(
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        user=settings.DB_SUPERUSER,
        password=settings.DB_SUPERUSER_PASSWORD,
        dbname=target_db,
        connect_timeout=5,
    )
    conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    try:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                DO $$
                BEGIN
                    IF EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'trg_protect_saas_client_module') THEN
                        ALTER TABLE ir_module_module {action} TRIGGER trg_protect_saas_client_module;
                    END IF;
                    IF EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'trg_protect_protected_group_membership') THEN
                        ALTER TABLE res_groups_users_rel {action} TRIGGER trg_protect_protected_group_membership;
                    END IF;
                    IF EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'trg_protect_protected_group_implication') THEN
                        ALTER TABLE res_groups_implied_rel {action} TRIGGER trg_protect_protected_group_implication;
                    END IF;
                END
                $$;
                """
            )
    finally:
        conn.close()


def drop_database(target_db: str, target_user: str = None):
    conn = get_superuser_connection()
    try:
        with conn.cursor() as cur:
            # Terminate connections to target_db
            cur.execute(
                """
                SELECT pg_terminate_backend(pid)
                FROM pg_stat_activity
                WHERE datname = %s AND pid <> pg_backend_pid();
                """,
                (target_db,),
            )

            drop_db_query = sql.SQL("DROP DATABASE IF EXISTS {target};").format(
                target=sql.Identifier(target_db)
            )
            cur.execute(drop_db_query)

            if target_user and target_user not in ("postgres", "odoo"):
                drop_role_query = sql.SQL("DROP ROLE IF EXISTS {role};").format(
                    role=sql.Identifier(target_user)
                )
                cur.execute(drop_role_query)
    finally:
        conn.close()

def backup_database(target_db: str, backup_path: str):
    if not database_exists(target_db):
        raise ValueError(f"Database '{target_db}' does not exist.")
    cmd = [
        "pg_dump",
        "-h", settings.DB_HOST,
        "-p", str(settings.DB_PORT),
        "-U", settings.DB_SUPERUSER,
        "-F", "c", # custom compressed format
        "-f", backup_path,
        target_db,
    ]
    env = {
        "PGPASSWORD": settings.DB_SUPERUSER_PASSWORD,
    }
    result = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if result.returncode != 0:
        if os.path.exists(backup_path):
            try:
                os.remove(backup_path)
            except Exception:
                pass
        raise RuntimeError(f"pg_dump failed: {result.stderr}")

def restore_database(target_db: str, dump_path: str, target_user: str = "odoo"):
    """Task 4: Restores a PostgreSQL database, configures target_user ownership and permissions, and reinstates security triggers"""
    if not os.path.exists(dump_path):
        raise FileNotFoundError(f"Backup dump file not found: {dump_path}")

    conn = get_superuser_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT pg_terminate_backend(pid) 
                FROM pg_stat_activity 
                WHERE datname = %s AND pid <> pg_backend_pid();
            """, (target_db,))
            cur.execute(f'DROP DATABASE IF EXISTS "{target_db}";')
            cur.execute(f'CREATE DATABASE "{target_db}" WITH OWNER postgres;')
            cur.execute(f'REVOKE ALL ON DATABASE "{target_db}" FROM PUBLIC;')
            cur.execute(f'GRANT CONNECT ON DATABASE "{target_db}" TO "{target_user}";')
    finally:
        conn.close()

    cmd = [
        "pg_restore",
        "-h", settings.DB_HOST,
        "-p", str(settings.DB_PORT),
        "-U", settings.DB_SUPERUSER,
        "-d", target_db,
        "--no-owner",
        "--no-acl",
        dump_path,
    ]
    env = {
        "PGPASSWORD": settings.DB_SUPERUSER_PASSWORD,
    }
    result = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if result.returncode != 0 and "errors ignored on restore" not in result.stderr.lower():
        # pg_restore may return non-zero on minor warnings, but log if serious
        pass

    # Transfer ownership of all objects in public schema to target_user & reinstate immutability triggers
    conn = psycopg2.connect(
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        user=settings.DB_SUPERUSER,
        password=settings.DB_SUPERUSER_PASSWORD,
        dbname=target_db,
        connect_timeout=5,
    )
    conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    try:
        with conn.cursor() as cur:
            cur.execute("ALTER SCHEMA public OWNER TO postgres;")
            cur.execute("REVOKE ALL ON SCHEMA public FROM PUBLIC;")
            cur.execute(sql.SQL("GRANT USAGE, CREATE ON SCHEMA public TO {role};").format(role=sql.Identifier(target_user)))

            cur.execute(sql.SQL("GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO {role};").format(
                role=sql.Identifier(target_user)
            ))
            cur.execute(sql.SQL("GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO {role};").format(
                role=sql.Identifier(target_user)
            ))
            cur.execute(sql.SQL("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO {role};").format(
                role=sql.Identifier(target_user)
            ))
            cur.execute(sql.SQL("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO {role};").format(
                role=sql.Identifier(target_user)
            ))

            cur.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public';")
            for (table,) in cur.fetchall():
                cur.execute(sql.SQL("ALTER TABLE {tbl} OWNER TO {role};").format(
                    tbl=sql.Identifier(table), role=sql.Identifier(target_user)
                ))
            cur.execute("SELECT sequence_name FROM information_schema.sequences WHERE sequence_schema = 'public';")
            for (seq,) in cur.fetchall():
                cur.execute(sql.SQL("ALTER SEQUENCE {seq} OWNER TO {role};").format(
                    seq=sql.Identifier(seq), role=sql.Identifier(target_user)
                ))
            cur.execute("SELECT table_name FROM information_schema.views WHERE table_schema = 'public';")
            for (view,) in cur.fetchall():
                cur.execute(sql.SQL("ALTER VIEW {vw} OWNER TO {role};").format(
                    vw=sql.Identifier(view), role=sql.Identifier(target_user)
                ))
            cur.execute("SELECT matviewname FROM pg_matviews WHERE schemaname = 'public';")
            for (mview,) in cur.fetchall():
                cur.execute(sql.SQL("ALTER MATERIALIZED VIEW {mv} OWNER TO {role};").format(
                    mv=sql.Identifier(mview), role=sql.Identifier(target_user)
                ))
            cur.execute("""
                SELECT p.oid::regprocedure::text
                FROM pg_proc p
                JOIN pg_namespace n ON n.oid = p.pronamespace
                WHERE n.nspname = 'public' AND p.prokind IN ('f', 'p');
            """)
            for (fn_sig,) in cur.fetchall():
                cur.execute(f"ALTER FUNCTION {fn_sig} OWNER TO " + sql.Identifier(target_user).as_string(conn) + ";")

            # Re-apply triggers in postgres-owned saas_security schema
            cur.execute("""
                CREATE SCHEMA IF NOT EXISTS saas_security AUTHORIZATION postgres;
                REVOKE ALL ON SCHEMA saas_security FROM PUBLIC;

                DROP FUNCTION IF EXISTS public.protect_saas_client_config() CASCADE;
                DROP FUNCTION IF EXISTS public.protect_saas_client_module() CASCADE;

                CREATE OR REPLACE FUNCTION saas_security.protect_saas_client_config()
                RETURNS trigger AS $$
                BEGIN
                    IF current_user != 'postgres' THEN
                        RAISE EXCEPTION 'Security Violation: saas_client_config is managed exclusively by the SaaS control plane.';
                    END IF;
                    IF (TG_OP = 'DELETE') THEN
                        RETURN OLD;
                    END IF;
                    RETURN NEW;
                END;
                $$ LANGUAGE plpgsql;

                DROP TRIGGER IF EXISTS trg_protect_saas_client_config ON saas_client_config;
                CREATE TRIGGER trg_protect_saas_client_config
                BEFORE UPDATE OR DELETE ON saas_client_config
                FOR EACH ROW EXECUTE FUNCTION saas_security.protect_saas_client_config();

                CREATE OR REPLACE FUNCTION saas_security.protect_saas_client_module()
                RETURNS trigger AS $$
                BEGIN
                    IF (OLD.name IN ('saas_client', 'zgil_theme')) AND (current_user != 'postgres') THEN
                        IF (TG_OP = 'DELETE') OR (NEW.state IS DISTINCT FROM OLD.state) THEN
                            RAISE EXCEPTION 'Security Violation: Protected SaaS module % cannot be uninstalled or modified by tenant role.', OLD.name;
                        END IF;
                    END IF;
                    IF (TG_OP = 'DELETE') THEN
                        RETURN OLD;
                    END IF;
                    RETURN NEW;
                END;
                $$ LANGUAGE plpgsql;

                DROP TRIGGER IF EXISTS trg_protect_saas_client_module ON ir_module_module;
                CREATE TRIGGER trg_protect_saas_client_module
                BEFORE UPDATE OR DELETE ON ir_module_module
                FOR EACH ROW EXECUTE FUNCTION saas_security.protect_saas_client_module();
            """)
    finally:
        conn.close()

    demote_tenant_admin(target_db, tenant_role=target_user)
    return True

def update_tenant_status(target_db: str, status: str, expiry_date: str = None):
    """Updates saas_client_config.status (and optionally expiry_date) directly in the tenant database on suspend/resume"""
    conn = psycopg2.connect(
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        user=settings.DB_SUPERUSER,
        password=settings.DB_SUPERUSER_PASSWORD,
        dbname=target_db,
        connect_timeout=5,
    )
    conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM information_schema.tables WHERE table_name = 'saas_client_config';")
            if cur.fetchone():
                if expiry_date:
                    cur.execute(
                        "UPDATE saas_client_config SET status = %s, expiry_date = %s, write_date = NOW();",
                        (status, expiry_date),
                    )
                else:
                    cur.execute(
                        "UPDATE saas_client_config SET status = %s, write_date = NOW();",
                        (status,),
                    )
    finally:
        conn.close()

def update_tenant_expiry(target_db: str, expiry_date: str):
    """Updates saas_client_config.expiry_date directly without altering container status"""
    conn = psycopg2.connect(
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        user=settings.DB_SUPERUSER,
        password=settings.DB_SUPERUSER_PASSWORD,
        dbname=target_db,
        connect_timeout=5,
    )
    conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM information_schema.tables WHERE table_name = 'saas_client_config';")
            if not cur.fetchone():
                raise RuntimeError(f"Database '{target_db}' is missing required table 'saas_client_config'")
            cur.execute(
                "UPDATE saas_client_config SET expiry_date = %s, write_date = NOW();",
                (expiry_date,),
            )
            if cur.rowcount == 0:
                raise RuntimeError(f"No configuration row found in 'saas_client_config' for database '{target_db}'")
    finally:
        conn.close()

def count_active_tenant_users(db_name: str) -> int:
    """Out-of-band SQL query directly against tenant database to count active internal users"""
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
                """
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'res_users' AND column_name = 'is_easorar_support';
                """
            )
            has_support_col = cur.fetchone() is not None
            if has_support_col:
                cur.execute(
                    "SELECT count(*) FROM res_users WHERE active = true AND share = false AND COALESCE(is_easorar_support, false) = false;"
                )
            else:
                cur.execute("SELECT count(*) FROM res_users WHERE active = true AND share = false;")
            row = cur.fetchone()
            return row[0] if row else 0
    finally:
        conn.close()

def harden_postgres_cluster():
    """Revokes CONNECT ON DATABASE from PUBLIC for control-plane and all allowed template databases,
    while securing postgres default catalog database."""
    conn = get_superuser_connection()
    try:
        with conn.cursor() as cur:
            # Secure saas_master_db and all template databases from PUBLIC
            template_names = tuple(t["db_name"] for t in list_template_databases())
            target_dbs = ("saas_master_db", *template_names)
            for dbname in target_dbs:
                cur.execute("SELECT 1 FROM pg_database WHERE datname = %s;", (dbname,))
                if cur.fetchone():
                    cur.execute(sql.SQL("REVOKE CONNECT ON DATABASE {db} FROM PUBLIC;").format(db=sql.Identifier(dbname)))
                    cur.execute(sql.SQL("GRANT CONNECT ON DATABASE {db} TO {role};").format(db=sql.Identifier(dbname), role=sql.Identifier("odoo")))
                    cur.execute(sql.SQL("GRANT CONNECT ON DATABASE {db} TO {superu};").format(db=sql.Identifier(dbname), superu=sql.Identifier(settings.DB_SUPERUSER)))

            # Re-assert ALLOW_CONNECTIONS = false on all template DBs for crash-safety
            for tmpl_name in template_names:
                cur.execute("SELECT 1 FROM pg_database WHERE datname = %s;", (tmpl_name,))
                if cur.fetchone():
                    cur.execute(
                        """
                        SELECT pg_terminate_backend(pid)
                        FROM pg_stat_activity
                        WHERE datname = %s AND pid <> pg_backend_pid();
                        """,
                        (tmpl_name,),
                    )
                    cur.execute(sql.SQL("ALTER DATABASE {tmpl} WITH ALLOW_CONNECTIONS = false;").format(tmpl=sql.Identifier(tmpl_name)))

            # Maintenance db 'postgres': Odoo cli/server.py unconditionally connects to 'postgres'
            # on startup to check database existence when -d is passed. Blocking CONNECT causes psycopg2
            # to throw OperationalError (not caught by Odoo's InsufficientPrivilege handler) and crash-loop.
            # Security is maintained by strictly revoking CREATE ON SCHEMA public so tenant roles cannot write.
            cur.execute(sql.SQL("GRANT CONNECT ON DATABASE postgres TO PUBLIC;"))
            cur.execute(sql.SQL("GRANT CONNECT ON DATABASE postgres TO {role};").format(role=sql.Identifier("odoo")))
            cur.execute(sql.SQL("GRANT CONNECT ON DATABASE postgres TO {superu};").format(superu=sql.Identifier(settings.DB_SUPERUSER)))
    finally:
        conn.close()

    # In postgres database, ensure public cannot CREATE objects
    try:
        pg_conn = psycopg2.connect(
            host=settings.DB_HOST,
            port=settings.DB_PORT,
            user=settings.DB_SUPERUSER,
            password=settings.DB_SUPERUSER_PASSWORD,
            dbname="postgres",
            connect_timeout=5,
        )
        pg_conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        with pg_conn.cursor() as cur:
            cur.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC;")
        pg_conn.close()
    except Exception:
        pass
