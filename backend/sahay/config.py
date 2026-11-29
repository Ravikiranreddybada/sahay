"""Central settings. Every knob that changes model behaviour lives here, so an eval run
can record the exact config it ran against (see evals/run_evals.py)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


def _model_default(provider: str, tier: str) -> str:
    from .llm.pricing import model_default

    return model_default(provider, tier)


def _local_model_default() -> str:
    from .llm.pricing import local_model_default

    return local_model_default()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SAHAY_", env_file=".env", extra="ignore")

    env: str = "prod"

    # LLM. Provider "auto" prefers Gemini when GEMINI_API_KEY is present, then Anthropic,
    # and otherwise uses the deterministic offline engine.
    llm_provider: str = "auto"  # auto | gemini | anthropic | offline
    model_fast: str = Field(default_factory=lambda: _model_default("anthropic", "fast"))  # intent, routing, verification
    model_smart: str = Field(default_factory=lambda: _model_default("anthropic", "smart"))  # answer synthesis, tool planning
    model_fallback: str = Field(default_factory=lambda: _model_default("anthropic", "fallback"))
    # Gemini 2.5 is restricted for newer Google AI Studio projects. Use the
    # current broadly-available Flash family by default; each can be overridden
    # with SAHAY_GEMINI_MODEL_* if the project has a different entitlement.
    # Flash-Lite is the currently available, low-latency model for this project.
    # Keeping the same model for both tiers avoids a slow unavailable primary tier
    # consuming the web proxy's response window before the safe fallback can run.
    gemini_model_fast: str = Field(default_factory=lambda: _model_default("gemini", "fast"))
    gemini_model_smart: str = Field(default_factory=lambda: _model_default("gemini", "smart"))
    gemini_model_fallback: str = Field(default_factory=lambda: _model_default("gemini", "fallback"))
    gemini_single_tier: bool = True
    llm_timeout_s: float = 20.0
    turn_timeout_s: float = 45.0
    edge_timeout_s: float = 60.0
    tool_timeout_s: float = 5.0
    shutdown_drain_s: float = 40.0
    llm_max_retries: int = 2
    # L3 of the degradation ladder (docs/04-system-design): when every model fails, the
    # deterministic offline engine answers instead of the turn crashing with a 500.
    degrade_to_offline: bool = True

    # Context engineering
    context_budget_tokens: int = 6000
    retrieval_top_k: int = 5
    retrieval_candidates: int = 20
    tei_endpoint: str | None = None
    tei_model: str = "bge-m3"
    reranker_endpoint: str | None = None
    local_llm_enabled: bool = False
    local_llm_endpoint: str | None = None
    local_llm_model: str = Field(default_factory=_local_model_default)
    distilled_classifier_path: Path | None = None
    distilled_classifier_threshold: float = 0.95
    query_normalizer_endpoint: str | None = None
    query_normalizer_enabled: bool = False
    shadow_sample_rate: float = 0.0
    shadow_candidate_model: str | None = None
    min_retrieval_score: float = 0.012  # RRF floor; below this we treat retrieval as a miss
    max_tool_steps: int = 4
    max_verify_retries: int = 1

    def model_tier_map(self, provider: str) -> dict[str, str | bool]:
        if provider == "gemini":
            return {
                "fast": self.gemini_model_fast,
                "smart": self.gemini_model_smart,
                "single_tier": self.gemini_single_tier,
            }
        return {"fast": self.model_fast, "smart": self.model_smart, "single_tier": False}

    # Reliability
    rate_limit_per_min: int = 30
    expected_replicas: int = 2
    semantic_cache_threshold: float = 0.93
    semantic_cache_ttl_s: int = 3600
    breaker_failures: int = 5
    breaker_reset_s: float = 30.0
    max_inflight_turns: int = 200  # global provider-protecting admission limit
    daily_user_token_budget: int = 100_000
    daily_user_cost_budget_usd: float = 10.0
    # H-9 transfer review must be complete before enabling outbound minimization.
    phi_minimization_enabled: bool = False
    backup_retention_days: int = 7
    guardrail_endpoint: str | None = None
    guardrail_enabled: bool = False
    guardrail_timeout_s: float = 0.3
    guardrail_fail_closed: bool = True

    # Storage. Dev = SQLite files; prod = Postgres/Redis URLs (see docs/SYSTEM_DESIGN.md).
    data_dir: Path = ROOT / "var"
    kb_dir: Path = ROOT / "data" / "kb"
    redis_url: str | None = None
    redis_auth_token: str | None = None
    redis_max_connections: int = 100
    redis_health_check_interval_s: int = 30
    redis_socket_timeout_s: float = 0.25
    redis_socket_connect_timeout_s: float = 0.5
    database_url: str | None = None
    # Divide the database connection budget across expected replicas.
    db_max_connections: int = 40
    db_expected_replicas: int = 2
    db_pool_min_size: int = 1

    # Auth. The API never trusts a user_id from the request body: it comes from a signed
    # session token. dev_login mints tokens for the seeded demo personas (dev only).
    auth_secret: str = "dev-only-secret-change-me"
    token_ttl_s: int = 12 * 3600
    dev_login: bool = False
    ops_key: str | None = None  # optional static key for ops endpoints (CI, dashboards)
    # Production identities are issued and verified by an OIDC provider.  The API accepts
    # only access tokens for this issuer/audience; it never exchanges a browser identity
    # for an application-signed token.
    oidc_issuer: str | None = None
    oidc_audience: str | None = None
    oidc_role_claim: str = "roles"
    oidc_ops_role: str = "ops"
    oidc_ops_mfa_values: str = "mfa,otp,webauthn,hwk"
    cors_origins: str = ""
    max_request_bytes: int = 1_048_576

    # Channels
    whatsapp_verify_token: str = "sahay-dev-verify"
    whatsapp_app_secret: str | None = None  # Meta app secret: verifies X-Hub-Signature-256
    whatsapp_access_token: str | None = None  # Graph API token; unset = outbox only (no network)
    whatsapp_phone_number_id: str | None = None
    outbox_encryption_key: str | None = None
    reminder_interval_s: int = 3600  # background vaccine-reminder sweep; 0 disables

    # Observability: OTLP/HTTP collector base URL (e.g. http://tempo:4318). Unset = no export.
    otlp_endpoint: str | None = None
    otlp_headers: str | None = None  # "Authorization=Basic xyz,X-Scope-OrgID=sahay"

    # Prompt version is part of every trace + cache key: a prompt change must never
    # be served from a cache filled by the old prompt.
    @property
    def prompt_version(self) -> str:
        from .agent.prompt_version import prompt_content_version

        return prompt_content_version()

    @property
    def domain_db(self) -> Path:
        return self.data_dir / "domain.sqlite"

    @property
    def traces_db(self) -> Path:
        return self.data_dir / "traces.sqlite"

    @property
    def checkpoint_db(self) -> Path:
        return self.data_dir / "checkpoints.sqlite"


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.data_dir.mkdir(parents=True, exist_ok=True)
    return s
