from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SMART_MCP_", extra="ignore")

    app_name: str = "Smart MCP Cloud Control Plane"
    policy_mode: str = "plan_only"
    capsule_ttl_minutes: int = Field(default=30, ge=5, le=240)
    default_balance: int = Field(default=500, ge=0)
    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_database: str = "smart-mcp"
    use_mongodb: bool = False


settings = Settings()
