import os

class Settings:
    AGENT_SECRET: str = os.getenv("AGENT_SECRET", "")
    if not AGENT_SECRET:
        raise RuntimeError("CRITICAL: Environment variable AGENT_SECRET must be set for SaaS agent security.")
    DB_HOST: str = os.getenv("DB_HOST", "db")
    DB_PORT: int = int(os.getenv("DB_PORT", "5432"))
    DB_SUPERUSER: str = os.getenv("DB_SUPERUSER", "postgres")
    DB_SUPERUSER_PASSWORD: str = os.getenv("DB_SUPERUSER_PASSWORD", "")
    if not DB_SUPERUSER_PASSWORD:
        raise RuntimeError("CRITICAL: Environment variable DB_SUPERUSER_PASSWORD must be set for database security.")
    DOCKER_NETWORK: str = os.getenv("DOCKER_NETWORK", "saas_tenant_net")
    BASE_DOMAIN: str = os.getenv("BASE_DOMAIN", "localhost")
    ODOO_IMAGE: str = os.getenv("ODOO_IMAGE", "odoo-tenant:19.0")
    INSTALL_MEMORY_LIMIT: str = os.getenv("INSTALL_MEMORY_LIMIT", "768m")
    MAX_CONCURRENT_INSTALLS: int = int(os.getenv("MAX_CONCURRENT_INSTALLS", "2"))
    INSTALL_TIMEOUT_SECONDS: int = int(os.getenv("INSTALL_TIMEOUT_SECONDS", "600"))
    DEFAULT_TEMPLATE_DB: str = os.getenv("DEFAULT_TEMPLATE_DB", "easorar_template_base")
    BACKUP_RETENTION_COUNT: int = int(os.getenv("BACKUP_RETENTION_COUNT", "7"))
    DEV_MODE: bool = os.getenv("DEV_MODE", "false").lower() in ("true", "1", "yes")
    HOST_ADDONS_SHARED: str = os.getenv("HOST_ADDONS_SHARED", "")
    HOST_ADDONS_CUSTOMERS: str = os.getenv("HOST_ADDONS_CUSTOMERS", "")

settings = Settings()
