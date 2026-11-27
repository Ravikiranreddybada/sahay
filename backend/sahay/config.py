"""Central settings. Every knob that changes model behaviour lives here, so an eval run
can record the exact config it ran against (see evals/run_evals.py)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SAHAY_", env_file=".env", extra="ignore")

    env: str = "dev"

    # LLM. Provider "auto" prefers Gemini when GEMINI_API_KEY is present, then Anthropic,
    # and otherwise uses the deterministic offline engine.
    llm_provider: str = "auto"  # auto | gemini | anthropic | offline
    model_fast: str = "claude-haiku-5-5"  # intent, routing, verification
    model_smart: str = "claude-sonnet-5-5"  # answer synthesis, tool planning
    model_fallback: str = "claude-haiku-5-5"  # used when the breaker opens on model_smart
    # Gemini 2.5 is restricted for newer Google AI Studio projects. Use the
    # current broadly-available Flash family by default; each can be overridden
    # with SAHAY_GEMINI_MODEL_* if the project has a different entitlement.
    # Flash-Lite is the currently available, low-latency model for this project.
    # Keeping the same model for both tiers avoids a slow unavailable primary tier
    # consuming the web proxy's response window before the safe fallback can run.
    gemini_model_fast: str = "gemini-3.5-flash-lite"
    gemini_model_smart: str = "gemini-3.5-flash-lite"
    gemini_model_fallback: str = "gemini-3.5-flash-lite"
    llm_timeout_s: float = 20.0
    llm_max_retries: int = 2
    # L3 of the degradation ladder (docs/04-system-design): when every model fails, the
    # deterministic offline engine answers instead of the turn crashing with a 500.
    degrade_to_offline: bool = True

    # Context engineering
    context_budget_tokens: int = 6000
    retrieval_top_k: int = 5
    retrieval_candidates: int = 20
    min_retrieval_score: float = 0.012  # RRF floor; below this we treat retrieval as a miss
    max_tool_steps: int = 4
    max_verify_retries: int = 1

    # Reliability
    rate_limit_per_min: int = 30
    semantic_cache_threshold: float = 0.93
    semantic_cache_ttl_s: int = 3600
    breaker_failures: int = 5
    breaker_reset_s: float = 30.0
    max_inflight_turns: int = 200  # global provider-protecting admission limit

    # Storage. Dev = SQLite files; prod = Postgres/Redis URLs (see docs/SYSTEM_DESIGN.md).
    data_dir: Path = ROOT / "var"
    kb_dir: Path = ROOT / "data" / "kb"
    redis_url: str | None = None
    database_url: str | None = None
    # One AsyncConnectionPool per process. Sizing math: with N_EXPECTED_REPLICAS ECS tasks
    # and a Postgres/Aurora max_connections budget B reserved for app traffic (after admin
    # and migration headroom), max_size should satisfy max_size * N_EXPECTED_REPLICAS <= B.
    # Defaults assume N_EXPECTED_REPLICAS=4 and B=80 (conservative single-instance budget),
    # giving max_size=20 with headroom.
    db_pool_min_size: int = 2
    db_pool_max_size: int = 20

    # Auth. The API never trusts a user_id from the request body: it comes from a signed
    # session token. dev_login mints tokens for the seeded demo personas (dev only).
    auth_secret: str = "dev-only-secret-change-me"
    token_ttl_s: int = 12 * 3600
    dev_login: bool = True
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
    reminder_interval_s: int = 3600  # background vaccine-reminder sweep; 0 disables

    # Observability: OTLP/HTTP collector base URL (e.g. http://tempo:4318). Unset = no export.
    otlp_endpoint: str | None = None
    otlp_headers: str | None = None  # "Authorization=Basic xyz,X-Scope-OrgID=sahay"

    # Prompt version is part of every trace + cache key: a prompt change must never
    # be served from a cache filled by the old prompt.
    prompt_version: str = "v4"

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
