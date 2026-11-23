import os

class Settings:
    AGENT_SECRET: str = os.getenv("AGENT_SECRET", "easorar_saas_secret_key_2026")
    DB_HOST: str = os.getenv("DB_HOST", "db")
    DB_PORT: int = int(os.getenv("DB_PORT", "5432"))
    DB_SUPERUSER: str = os.getenv("DB_SUPERUSER", "postgres")
    DB_SUPERUSER_PASSWORD: str = os.getenv("DB_SUPERUSER_PASSWORD", "postgres")
    DOCKER_NETWORK: str = os.getenv("DOCKER_NETWORK", "saas_tenant_net")
    BASE_DOMAIN: str = os.getenv("BASE_DOMAIN", "localhost")
    ODOO_IMAGE: str = os.getenv("ODOO_IMAGE", "odoo-tenant:19.0")
    ALLOWED_TEMPLATE_DBS: tuple[str, ...] = ("odoo_template_base", "odoo_template_retail")
    DEFAULT_TEMPLATE_DB: str = os.getenv("DEFAULT_TEMPLATE_DB", "odoo_template_retail")
    DEV_MODE: bool = os.getenv("DEV_MODE", "false").lower() in ("true", "1", "yes")
    HOST_ADDONS_SHARED: str = os.getenv("HOST_ADDONS_SHARED", "")
    HOST_ADDONS_CUSTOMERS: str = os.getenv("HOST_ADDONS_CUSTOMERS", "")

settings = Settings()
