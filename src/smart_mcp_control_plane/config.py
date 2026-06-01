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
    llm_provider: str = "openrouter"
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    llm_model: str = "qwen/qwen3-coder"
    llm_timeout_seconds: int = Field(default=30, ge=1, le=120)
    llm_max_tokens: int = Field(default=1200, ge=128, le=8000)
    llm_temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    llm_request_logging_enabled: bool = True


settings = Settings()
