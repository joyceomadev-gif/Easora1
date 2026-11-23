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
                    "CREATE ROLE {role} WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT CONNECTION LIMIT 25 PASSWORD %s;"
                ).format(role=sql.Identifier(target_user))
                cur.execute(create_role_query, (target_password,))
            else:
                alter_role_query = sql.SQL(
                    "ALTER ROLE {role} WITH NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT CONNECTION LIMIT 25 PASSWORD %s;"
                ).format(role=sql.Identifier(target_user))
                cur.execute(alter_role_query, (target_password,))

            # 4. Set owner and grant privileges safely
            owner_query = sql.SQL("ALTER DATABASE {target} OWNER TO {role};").format(
                target=sql.Identifier(target_db),
                role=sql.Identifier(target_user),
            )
            cur.execute(owner_query)

            grant_query = sql.SQL("GRANT ALL PRIVILEGES ON DATABASE {target} TO {role};").format(
                target=sql.Identifier(target_db),
                role=sql.Identifier(target_user),
            )
            cur.execute(grant_query)

            # Strict Access Lockdown: Revoke connect from public, grant strictly to target_user and odoo
            cur.execute(sql.SQL("REVOKE CONNECT ON DATABASE {target} FROM PUBLIC;").format(target=sql.Identifier(target_db)))
            cur.execute(sql.SQL("GRANT CONNECT ON DATABASE {target} TO {role};").format(target=sql.Identifier(target_db), role=sql.Identifier(target_user)))
            cur.execute(sql.SQL("GRANT CONNECT ON DATABASE {target} TO {admin_role};").format(target=sql.Identifier(target_db), admin_role=sql.Identifier("odoo")))
    finally:
        conn.close()

    # 5. Fix C2 & N2: Connect directly to target_db to grant privileges and transfer
    # table, sequence, and view ownership to target_user without cluster-wide REASSIGN OWNED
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
            grant_schema_query = sql.SQL("GRANT ALL ON SCHEMA public TO {role};").format(
                role=sql.Identifier(target_user)
            )
            cur.execute(grant_schema_query)

            grant_tables_query = sql.SQL("GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO {role};").format(
                role=sql.Identifier(target_user)
            )
            cur.execute(grant_tables_query)

            grant_seq_query = sql.SQL("GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO {role};").format(
                role=sql.Identifier(target_user)
            )
            cur.execute(grant_seq_query)

            alter_default_tables = sql.SQL("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO {role};").format(
                role=sql.Identifier(target_user)
            )
            cur.execute(alter_default_tables)

            alter_default_seq = sql.SQL("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO {role};").format(
                role=sql.Identifier(target_user)
            )
            cur.execute(alter_default_seq)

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
            cur.execute(
                """
                INSERT INTO saas_client_config (name, tenant_id, subdomain, secret_token, master_url, max_internal_users, status, expiry_date, create_date, write_date)
                VALUES (%s, %s, %s, %s, %s, %s, 'running', %s, NOW(), NOW());
                """,
                (f"Config {subdomain}", tenant_id, subdomain, sso_secret, master_url or f"http://saas-master-odoo:8069", max_users, expiry_date),
            )

            # 2. Hash admin password if provided (Fix C4)
            pw_hash = pbkdf2_sha512.hash(admin_password) if admin_password else None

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
    except Exception as e:
        # Fix C5: Log and re-raise so provisioning fails loudly on DB seeding errors
        raise RuntimeError(f"Failed to seed tenant configuration or credentials: {str(e)}")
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
        raise RuntimeError(f"pg_dump failed: {result.stderr}")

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
            # Secure saas_master_db and all allowed template databases from PUBLIC
            target_dbs = ("saas_master_db", *settings.ALLOWED_TEMPLATE_DBS)
            for dbname in target_dbs:
                cur.execute("SELECT 1 FROM pg_database WHERE datname = %s;", (dbname,))
                if cur.fetchone():
                    cur.execute(sql.SQL("REVOKE CONNECT ON DATABASE {db} FROM PUBLIC;").format(db=sql.Identifier(dbname)))
                    cur.execute(sql.SQL("GRANT CONNECT ON DATABASE {db} TO {role};").format(db=sql.Identifier(dbname), role=sql.Identifier("odoo")))
                    cur.execute(sql.SQL("GRANT CONNECT ON DATABASE {db} TO {superu};").format(db=sql.Identifier(dbname), superu=sql.Identifier(settings.DB_SUPERUSER)))

            # Re-assert ALLOW_CONNECTIONS = false on all template DBs for crash-safety
            for tmpl_name in settings.ALLOWED_TEMPLATE_DBS:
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
