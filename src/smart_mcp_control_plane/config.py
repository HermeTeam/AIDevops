from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _load_dotenv_env() -> None:
    """Load .env vars not prefixed with SMART_MCP_ into os.environ (DIGITALOCEAN_API_TOKEN etc.)."""
    import os as _os
    from pathlib import Path as _Path
    env_path = _Path(__file__).resolve().parents[3] / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if key.startswith("SMART_MCP_"):
            continue
        value = value.strip().strip("\"'")
        if key not in _os.environ:
            _os.environ[key] = value


_load_dotenv_env()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SMART_MCP_", extra="ignore", env_file=".env", env_file_encoding="utf-8")

    app_name: str = "Smart MCP Cloud Control Plane"
    policy_mode: str = "plan_only"
    capsule_ttl_minutes: int = Field(default=30, ge=5, le=240)
    default_balance: int = Field(default=500, ge=0)
    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_database: str = "smart-mcp"
    use_mongodb: bool = False
    log_level: str = "INFO"
    llm_provider: str = "openrouter"
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    llm_model: str = "deepseek/deepseek-v4-flash"
    llm_timeout_seconds: int = Field(default=30, ge=1, le=120)
    llm_max_tokens: int = Field(default=1200, ge=128, le=8000)
    llm_temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    request_logging_enabled: bool = False
    llm_request_logging_enabled: bool = False
    cors_allowed_origins: str = "http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173,http://127.0.0.1:5173"
    cors_allow_credentials: bool = True
    mcp_catalog_path: str = "/app/allmcps"
    mcp_enabled_providers: str = "all"
    mcp_auto_connect_servers: bool = False
    mcp_fail_on_missing_catalog: bool = True
    mcp_server_timeout_seconds: int = Field(default=30, ge=5, le=120)
    mcp_strict_init: bool = True
    mcp_session_ttl_minutes: int = Field(default=60, ge=5, le=1440)
    mcp_idle_ttl_minutes: int = Field(default=30, ge=1, le=1440)
    mcp_http_max_body_bytes: int = Field(default=1_048_576, ge=1024, le=16_777_216)
    dynamic_tool_access_enabled: bool = True
    dangerous_tools_visible_with_gates: bool = True
    tool_confirmation_ttl_minutes: int = Field(default=10, ge=1, le=120)
    tool_confirmation_require_phrase_for_l4_l5: bool = True
    agent_confirmation_enabled: bool = False
    agent_confirmation_max_default_risk: str = "L2"
    approval_required_for_l5: bool = True
    dynamic_tool_discovery_enabled: bool = True
    dynamic_tool_discovery_max_servers: int = Field(default=5, ge=1, le=50)
    dynamic_tool_discovery_timeout_seconds: int = Field(default=10, ge=1, le=120)
    dynamic_tool_discovery_cache_ttl_seconds: int = Field(default=300, ge=30, le=3600)
    dynamic_tool_discovery_include_mutating_tools: bool = True


settings = Settings()
