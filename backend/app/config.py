from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = ""
    eval_token_enabled: bool = True
    # Agent interpreter: "rules" (default, no model, fully offline), "openai" (any OpenAI-compatible
    # endpoint), "ollama" (local), or "mock" (tests only). The model never sees tool results.
    llm_provider: str = "rules"
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    llm_timeout_seconds: float = 20.0
    agent_mcp_url: str = ""  # empty = call this app's /mcp in-process
    agent_session_ttl_seconds: int = 1800
    # Where the MCP server finds the commerce API. Empty = this same app, called in-process through its HTTP interface.
    commerce_api_base_url: str = ""
    public_base_url: str = "http://localhost:8000"

    # Commerce rules. Money is integer paise everywhere internally.
    confirmation_ttl_seconds: int = 300
    high_value_threshold_paise: int = 200_000  # orders strictly above this need a second confirmation
    courier_speed_kmph: float = 20.0
    order_step_seconds: int = 30  # simulator: time spent in each lifecycle stage


settings = Settings()
