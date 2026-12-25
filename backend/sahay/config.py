"""Central settings. Every knob that changes model behaviour lives here, so an eval run
can record the exact config it ran against (see evals/run_evals.py)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field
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
    llm_provider: str = "auto"  # auto | gemini | anthropic | vllm | offline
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
    # MCP service credentials are rotated in Secrets Manager.  A retiring value
    # remains accepted briefly so independently deployed hub and service tasks
    # can roll without an authentication outage.
    mcp_token_previous: str | None = None
    mcp_token_rotation_grace_s: int = Field(3600, ge=0)
    shutdown_drain_s: float = 40.0
    llm_max_retries: int = 2
    # Sampling is pinned per call kind: routing, planning and repair must be repeatable.
    llm_temperature_deterministic: float = Field(0.0, ge=0.0, le=1.0)
    llm_temperature_answer: float = Field(0.2, ge=0.0, le=1.0)
    # L3 of the degradation ladder (docs/04-system-design): when every model fails, the
    # deterministic offline engine answers instead of the turn crashing with a 500.
    degrade_to_offline: bool = True

    # Context engineering
    context_budget_tokens: int = 6000
    retrieval_top_k: int = 5
    retrieval_candidates: int = 20
    tei_endpoint: str | None = None
    tei_model: str = "bge-m3"
    gemini_embedding_model: str | None = None  # for example gemini-embedding-2; sends the documents and each question to Google
    reranker_endpoint: str | None = None
    tei_timeout_s: float = 3.0  # one query embedding; past it, keyword search answers alone
    reranker_timeout_s: float = 3.0  # past it, the fused order is kept
    local_llm_enabled: bool = False
    local_llm_endpoint: str | None = None
    local_llm_model: str = Field(default_factory=_local_model_default)
    distilled_classifier_path: Path | None = None
    distilled_classifier_threshold: float = 0.95
    stt_endpoint: str | None = None
    stt_fallback_endpoint: str | None = None
    tts_endpoint: str | None = None
    tts_fallback_endpoint: str | None = None
    media_max_bytes: int = Field(12_000_000, ge=1)
    document_max_bytes: int = Field(12_000_000, ge=1)
    faithfulness_judge: bool = False  # second model call per answer: does every claim follow from the context?
    multi_query: bool = False  # search with the person's own words and the rewrite, then join the two result lists
    corrective_rag: bool = False  # nothing found, or "I do not know" from documents: search once more, wider
    specialists: bool = False  # per-domain agent prompts, picked by the classified intent
    ocr_endpoint: str | None = None  # OpenAI-compatible/local OCR service; unset means photos are unavailable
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
    emergency_model_check_enabled: bool = True  # may only raise urgency; rules remain outage-safe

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
    # Experimental and incomplete: PostgresHybridIndex does not yet match the HybridIndex interface
    # (async search, no chunks), so enabling it breaks chat. Off = each process indexes in memory.
    shared_index_enabled: bool = False
    # Divide the database connection budget across expected replicas.
    db_max_connections: int = 40
    db_expected_replicas: int = 2
    db_pool_min_size: int = 1

    # Auth. The API never trusts a user_id from the request body: it comes from a signed
    # session token. dev_login mints tokens for the seeded demo personas (dev only).
    auth_secret: str = "dev-only-secret-change-me"
    token_ttl_s: int = 12 * 3600
    dev_login: bool = False
    # Public demo (SAHAY_ENV=demo): each visitor gets their own copy of a demo family.
    demo_sandbox: bool | None = None  # unset = on in demo, off elsewhere
    demo_sandbox_ttl_s: int = Field(13 * 3600, ge=60)  # since last sign-in; outlives the token
    demo_sandbox_max: int = Field(500, ge=1)
    # Daily caps on real model calls, counted in the database. 0 = no cap. Past a cap the
    # offline engine answers.
    llm_daily_call_limit: int = Field(0, ge=0)
    llm_daily_call_limit_per_user: int = Field(0, ge=0)
    # Real clients: staff accounts, their own connections and a locked database. Needs its own deployment and database.
    platform_live: bool = False
    # Fernet keys for client secrets, newest first, comma separated. Never the session secret.
    connection_keys: str | None = None
    org_turns_per_min: int = Field(120, ge=1)  # defaults for a client; its own row can change them
    org_max_inflight: int = Field(20, ge=1)
    org_daily_tokens: int = Field(2_000_000, ge=0)
    org_daily_cost_usd: float = Field(50.0, ge=0)
    invite_ttl_s: int = Field(7 * 86_400, ge=60)
    ops_key: str | None = None  # optional static key for ops endpoints (CI, dashboards)
    mcp_public_url: str | None = None  # public base URL of this API; set to offer MCP to outside clients
    web_public_url: str = "http://127.0.0.1:3000"  # where a person approves such a connection
    # Production identities are issued and verified by an OIDC provider.  The API accepts
    # only access tokens for this issuer/audience; it never exchanges a browser identity
    # for an application-signed token.
    # "Continue with Google" for demo email accounts through Neon Auth (needs dev_login): the branch's Auth URL.
    neon_auth_url: str | None = None
    oidc_issuer: str | None = None
    oidc_audience: str | None = None
    oidc_role_claim: str = "roles"
    oidc_ops_role: str = "ops"
    oidc_ops_mfa_values: str = "mfa,otp,webauthn,hwk"
    cors_origins: str = ""
    max_request_bytes: int = 1_048_576
    upload_max_request_bytes: int = 4_300_000  # document uploads; under the web host's body limit

    # Channels
    whatsapp_verify_token: str = "sahay-dev-verify"
    whatsapp_app_secret: str | None = None  # Meta app secret: verifies X-Hub-Signature-256
    whatsapp_access_token: str | None = None  # Graph API token; unset = outbox only (no network)
    whatsapp_phone_number_id: str | None = None
    outbox_encryption_key: str | None = None
    # E-mail through Resend. Without a key, a sender address and the outbox key above, an e-mail is only simulated.
    email_api_key: str | None = None
    email_from: str | None = None  # for example "Sahay <no-reply@example.org>"; the domain must be verified at the provider
    report_link_ttl_s: int = Field(7 * 86_400, ge=3600)
    reminder_interval_s: int = 3600  # background vaccine-reminder sweep; 0 disables
    outbox_lease_s: float = Field(30.0, gt=0)
    outbox_max_attempts: int = Field(8, ge=1)  # after this many tries a message is `dead`
    worker_metrics_port: int = 0  # Prometheus port for the worker process; 0 disables
    # A WhatsApp number acts for an account only after it sends back a one-time code (H-5).
    whatsapp_link_required: bool = True
    whatsapp_link_code_ttl_s: int = 600
    whatsapp_nonce_ttl_s: int = 300  # a write confirmed over WhatsApp needs a code this fresh
    whatsapp_reminder_template_id: str | None = None
    event_export_enabled: bool = False
    event_export_path: Path | None = None

    # Privacy. Retention runs only while the `retention` feature flag is on (sahay/flags.py).
    # Day counts are engineering defaults from human-decisions.md H-3, not legal requirements.
    retention_traces_days: int = Field(30, ge=1)
    retention_feedback_days: int = Field(90, ge=1)
    retention_handoffs_days: int = Field(30, ge=1)
    retention_outbox_days: int = Field(30, ge=1)
    retention_inbound_seen_days: int = Field(7, ge=1)
    retention_inbound_jobs_days: int = Field(7, ge=1)
    retention_idempotency_days: int = Field(7, ge=1)
    retention_reminder_log_days: int = Field(90, ge=1)
    retention_access_audit_days: int = Field(365, ge=1)
    retention_batch_size: int = Field(500, ge=1, le=10_000)
    retention_max_batches: int = Field(200, ge=1)  # per table per run
    retention_interval_s: int = Field(3600, ge=60)
    # Demo only: keep a free host awake in these hours (IST). Render sets RENDER_EXTERNAL_URL itself; equal hours turn it off.
    keep_awake_url: str | None = Field(None, validation_alias=AliasChoices("SAHAY_KEEP_AWAKE_URL", "RENDER_EXTERNAL_URL"))
    keep_awake_from_hour: int = Field(9, ge=0, le=24)
    keep_awake_to_hour: int = Field(21, ge=0, le=24)
    reauth_max_age_s: int = Field(600, ge=30)  # erasure needs a sign-in this recent
    erasure_attempts: int = Field(3, ge=1)  # immediate tries per store before queueing a retry
    audit_pseudonym_key: str | None = None  # unset = derived from auth_secret
    # Family consent: "auto" = local fake sender in dev, nothing elsewhere. "fake" is dev only.
    otp_provider: str = "auto"  # auto | fake | none
    consent_otp_ttl_s: int = 600
    consent_otp_max_attempts: int = Field(5, ge=1)
    # Shown before first chat while the `disclaimer_gate` flag is on. Draft wording: not approved.
    disclaimer_text: str = (
        "Sahay is an information assistant. It does not diagnose, prescribe or replace a doctor. "
        "In an emergency call 112 or go to the nearest hospital."
    )

    # Network edge. X-Forwarded-For is believed only when the direct peer is in this
    # comma-separated CIDR list.
    trusted_proxy_cidrs: str = ""
    ip_rate_limit_per_min: int = Field(60, ge=1)  # unauthenticated routes, per client address
    webhook_ip_rate_limit_per_min: int = Field(1200, ge=1)  # Meta sends bursts from few addresses

    # Pluggable medicine data ("module:attribute" of a factory); unset = the curated demo tables.
    drug_catalog_provider: str | None = None
    interaction_source: str | None = None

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
