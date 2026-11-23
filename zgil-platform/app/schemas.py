from pydantic import BaseModel, Field, field_validator
from typing import Optional, List
import re

IDENTIFIER_REGEX = re.compile(r"^[a-z0-9][a-z0-9-]{1,28}[a-z0-9]$")

class TenantCreateRequest(BaseModel):
    tenant_id: str = Field(..., description="Unique alphanumeric identifier for tenant (e.g. 'farm-1')")
    subdomain: str = Field(..., description="Target subdomain (e.g. 'farm')")
    admin_name: str = Field(default="Administrator", description="Default admin name")
    admin_email: str = Field(default="admin@example.com", description="Default admin email / login")
    admin_password: Optional[str] = Field(default="admin", description="Admin password")
    sso_secret: Optional[str] = Field(default=None, description="Per-tenant SSO shared secret")
    max_users: int = Field(default=5, description="Maximum allowed internal users")
    expiry_date: Optional[str] = Field(default=None, description="Plan expiration date (YYYY-MM-DD)")
    master_url: Optional[str] = Field(default="http://saas-master-odoo:8069", description="Master Odoo telemetry URL")
    template_db: Optional[str] = Field(default="odoo_template_base", description="Template database to clone from")
    modules: List[str] = Field(default_factory=list, description="Extra modules to install/activate")
    memory_limit: str = Field(default="512m", description="Docker memory limit (e.g. 512m, 1g)")
    cpu_limit: float = Field(default=0.5, description="CPU quota limit (e.g. 0.5 for half core)")

    @field_validator("tenant_id", "subdomain")
    @classmethod
    def validate_identifier(cls, v: str) -> str:
        clean = v.strip().lower()
        if not IDENTIFIER_REGEX.match(clean):
            raise ValueError("Must be 3-30 lowercase alphanumeric characters and hyphens, starting and ending with an alphanumeric character.")
        return clean

    @field_validator("template_db")
    @classmethod
    def validate_template_db(cls, v: Optional[str]) -> str:
        if not v:
            return "odoo_template_base"
        clean = v.strip().lower()
        if not re.match(r"^[a-z0-9_]{3,40}$", clean):
            raise ValueError("Template DB name must contain only lowercase alphanumeric characters and underscores.")
        return clean

class TenantResponse(BaseModel):
    tenant_id: str
    container_id: Optional[str] = None
    container_name: Optional[str] = None
    subdomain: str
    url: str
    db_name: str
    status: str
    message: str

class TenantActionResponse(BaseModel):
    tenant_id: str
    action: str
    status: str
    message: str

class TenantResumeRequest(BaseModel):
    expiry_date: Optional[str] = Field(default=None, description="Optional updated expiration date (YYYY-MM-DD)")

class JobStatusResponse(BaseModel):
    job_id: str
    action: str
    status: str
    tenant_id: str
    error: Optional[str] = None
    result: Optional[dict] = None

class HealthResponse(BaseModel):
    status: str
    docker_connected: bool
    postgres_connected: bool
    active_tenants: int
    total_containers: int
