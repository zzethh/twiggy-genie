from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # "production" fails closed: it needs DATABASE_URL, a migrated schema and explicit (non-wildcard) CORS, and never auto-creates tables.
    app_env: str = "development"
    database_url: str = ""
    # Throwaway-user endpoint (POST /api/eval/token) for demos and the hackathon harness. OFF unless you turn it on.
    eval_token_enabled: bool = False
    token_ttl_seconds: int = 7 * 86400  # sign-up / login tokens
    eval_token_ttl_seconds: int = 86400  # demo tokens
    eval_token_rate_limit_requests: int = 30  # per client address
    eval_token_rate_limit_window_seconds: int = 60
    # Comma-separated IPs/CIDRs of reverse proxies whose X-Forwarded-For is believed (e.g. the Caddy container). Empty = trust none.
    trusted_proxies: str = ""
    security_headers: bool = True
    log_format: str = "text"  # text | json
    log_level: str = "INFO"
    # Agent interpreter: "rules" (default, no model, fully offline), "openai" (any OpenAI-compatible
    # endpoint), "ollama" (local), or "mock" (tests only). The model never sees tool results.
    llm_provider: str = "rules"
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    llm_timeout_seconds: float = 20.0
    agent_mcp_url: str = ""  # empty = call this app's /mcp in-process
    agent_session_ttl_seconds: int = 1800  # idle time before a conversation expires (sliding)
    agent_session_store: str = "postgres"  # postgres (persistent, shared by instances) | memory (one process, tests)
    agent_session_retention_seconds: int = 86400  # expired conversations are deleted this long after they expire
    agent_session_lease_seconds: int = 180  # a turn holds its conversation this long at most; a crashed holder is overtaken after it
    agent_session_wait_seconds: float = 25.0  # how long a second message waits for the first to finish before SESSION_BUSY
    agent_turn_timeout_seconds: float = 90.0  # how long a streamed request waits before telling the browser to check back

    # Process-local rate limits (one worker only). 0 disables a limit.
    agent_rate_limit_requests: int = 30
    agent_rate_limit_window_seconds: int = 60
    auth_rate_limit_requests: int = 10  # signup + login, per client IP
    auth_rate_limit_window_seconds: int = 60

    cors_allowed_origins: str = "http://localhost:5173"  # comma-separated; production is same-origin and needs none
    frontend_dist: str = ""  # built SPA to serve; empty = <repo>/frontend/dist if it exists
    # Where the MCP server finds the commerce API. Empty = this same app, called in-process through its HTTP interface.
    commerce_api_base_url: str = ""
    public_base_url: str = "http://localhost:8000"

    # Commerce rules. Money is integer paise everywhere internally.
    confirmation_ttl_seconds: int = 300
    high_value_threshold_paise: int = 200_000  # orders strictly above this need a second confirmation
    courier_speed_kmph: float = 20.0
    order_step_seconds: int = 30  # simulator: time spent in each lifecycle stage


settings = Settings()
