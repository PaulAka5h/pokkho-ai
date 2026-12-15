from typing import Literal

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


# Calibrated analysis thresholds per embedding provider (DOCS/eval_results.md).
# e5 (2026-11-20, 20-Act set): relevant queries' best cosine >= 0.80, unrelated <= 0.78.
# gemini-embedding-001 v1 (2026-11-21, 19-Act demo set, eval/retrieval.py): 33 relevant
# queries' best cosine >= 0.658, 12 off-topic <= 0.589; midpoint of the gap = 0.624.
# e5_small_onnx (2026-11-22, 19-Act set, rewrite + k=30/dense 1.5, eval/retrieval.py): relevant best
# cosine >= 0.83, off-topic <= 0.81, midpoint 0.82. PROVISIONAL: recalibrate on the full corpus.
DEFAULT_MIN_SIMILARITY = {"e5_small_onnx": 0.82, "local": 0.79, "hf_api": 0.79, "gemini": 0.624}


MOCK_REFUSED = ("The mock AI provider is not available: remove 'mock' from LLM_PROVIDER, "
                "LLM_APPROVED_PROVIDERS and LLM_FALLBACK_CHAIN (use LLM_FALLBACK_CHAIN="
                "groq,openrouter,gemini,gemini_fallback).")
CHAIN_NAMES = frozenset({"gemini", "gemini_fallback", "groq", "openrouter", "ollama"})


class PriorityWeights(BaseModel):
    """Points per priority factor (deterministic, no LLM). Env PRIORITY_WEIGHTS as JSON overrides any of them."""

    model_config = ConfigDict(extra="forbid")

    hearing_within_1_day: int = Field(default=100, ge=0)
    hearing_within_3_days: int = Field(default=70, ge=0)
    hearing_within_7_days: int = Field(default=45, ge=0)
    hearing_within_14_days: int = Field(default=25, ge=0)
    deadline_overdue: int = Field(default=90, ge=0)
    deadline_within_3_days: int = Field(default=60, ge=0)
    deadline_within_7_days: int = Field(default=30, ge=0)
    facts_to_confirm: int = Field(default=15, ge=0)
    documents_processing: int = Field(default=10, ge=0)
    documents_failed: int = Field(default=20, ge=0)
    analysis_missing: int = Field(default=20, ge=0)
    analysis_outdated: int = Field(default=15, ge=0)
    strategy_missing: int = Field(default=15, ge=0)
    strategy_outdated: int = Field(default=10, ge=0)
    open_tasks: int = Field(default=10, ge=0)
    client_not_updated: int = Field(default=20, ge=0)
    inactive: int = Field(default=25, ge=0)
    inactive_after_days: int = Field(default=30, ge=1, le=365)
    urgent_threshold: int = Field(default=60, ge=0, description="Score at or above which a case is 'urgent'")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = Field(default="PokkhoAI API", min_length=1)
    app_env: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    database_url: str | None = Field(default=None, min_length=1)
    # Precedents pilot (separate DB, read-only role prec_reader). Off by default: lawyer analysis
    # only, never the client dashboard (DOCS/precedents_step6_plan.md).
    precedents_enabled: bool = False
    precedents_database_url: str | None = Field(default=None, min_length=1)
    # Areas whose precedents may be shown (JSON list in the env). cheating_breach_of_trust is off: the eval
    # found no on-point cards there (DOCS/precedents_eval.md). crpc_bail_quashing = bail and s.561A.
    precedents_areas: list[Literal["ni_act_138", "cheating_breach_of_trust", "crpc_bail_quashing", "family", "land",
                                  "narcotics_2018"]] = [
        "land", "crpc_bail_quashing", "ni_act_138", "family"]
    app_origin: AnyHttpUrl = "http://localhost:3000"
    resend_api_key: SecretStr | None = None
    email_from: str | None = None
    session_cookie_secure: bool | None = None
    session_idle_minutes: int = Field(default=30, gt=0)
    session_absolute_hours: int = Field(default=12, gt=0)
    mfa_encryption_key: str | None = None

    # Object storage (MinIO / S3). Keys are cases/{case_id}/documents/{document_id}.
    minio_endpoint: str | None = None
    minio_access_key: str | None = None
    minio_secret_key: SecretStr | None = None
    minio_bucket: str | None = None
    minio_secure: bool = False
    # Optional; set for S3-compatible hosts that need it (Backblaze B2: the region in
    # the endpoint, e.g. us-west-004). The endpoint is host[:port] only, no scheme/path.
    minio_region: str | None = None

    # Malware scanning: "none" means not configured (dev processes with a warning;
    # production refuses uploads).
    malware_scanner: Literal["none"] = "none"
    ocr_languages: str = "ben+eng"
    # Highest OCR render resolution; photos are scaled to an A4 page at this DPI.
    # 300 is Tesseract's sweet spot; Dockerfile.render uses 200 to fit 512 MB.
    ocr_dpi: int = Field(default=300, ge=100, le=600)
    # Documents extracted (rendered + OCR'd) at once per process; others wait their turn.
    # 1 keeps a 512 MB server safe: two scans at once measured 501 MiB with e5-small loaded.
    extraction_max_concurrent: int = Field(default=1, ge=1, le=16)
    # Per-document limits (env MAX_PDF_PAGES, MAX_UPLOAD_MB). The database allows up to 100 MB.
    max_pdf_pages: int = Field(default=1000, gt=0, le=2000)
    max_upload_mb: int = Field(default=100, gt=0, le=100)
    # Per-case limits, enforced inside the upload transaction so parallel uploads cannot exceed them.
    max_documents_per_case: int = Field(default=100, gt=0)
    max_case_pages: int = Field(default=10_000, gt=0)
    # Direct-to-storage uploads: the presigned PUT URL lives this long; a pending upload that was never
    # finalized is removed after pending_upload_ttl_minutes.
    upload_url_ttl_seconds: int = Field(default=600, ge=60, le=3600)
    pending_upload_ttl_minutes: int = Field(default=60, ge=5)
    # An extraction that hits the AI quota pauses and the worker resumes it after this many minutes.
    quota_pause_minutes: int = Field(default=30, ge=1)
    # Storage guard: Neon free is 512 MB. A warning is logged past this share of the limit.
    db_size_limit_mb: int = Field(default=512, gt=0)
    db_size_warn_ratio: float = Field(default=0.8, gt=0, le=1)
    storage_check_minutes: int = Field(default=30, ge=1)
    # Background jobs (OCR and fact extraction) run in one in-process asyncio worker; their state
    # lives in the database, so a restart resumes at the last finished page or chunk. True runs a
    # job inside the request that created it (tests, scripts); False is for servers.
    process_documents_inline: bool = False
    worker_enabled: bool = True
    # A job whose heartbeat is older than this is taken over by the worker (it crashed or restarted).
    job_lease_seconds: int = Field(default=300, ge=5)
    worker_poll_seconds: float = Field(default=3.0, gt=0)
    # Fact extraction chunks: at most this many pages (and the extractor's character budget).
    extraction_chunk_pages: int = Field(default=10, ge=1, le=50)
    # Pause between LLM calls of one extraction, to stay inside free-tier rate limits.
    extraction_chunk_delay_seconds: float = Field(default=2.0, ge=0)
    # Documents stuck in 'processing' longer than this are marked failed (retryable)
    # by a sweep at startup and by `python -m app.documents.recovery`.
    stuck_processing_minutes: int = Field(default=30, ge=5)
    sweep_stuck_documents_on_startup: bool = True

    # Fact extraction LLM. Only providers listed in DOCS/providers.md may be approved.
    # There is no mock provider (rejected at startup, see reject_mock_ai). Set LLM_FALLBACK_CHAIN.
    llm_provider: Literal["ollama", "gemini", "groq", "openrouter"] | None = None
    llm_approved_providers: str = "groq,openrouter,gemini"
    llm_base_url: str | None = None
    llm_model: str | None = None
    llm_timeout_seconds: float = Field(default=120, gt=0)
    # Per-organization LLM token budgets (input + output tokens; 0 = unlimited). A row in
    # public.org_token_budgets overrides them for one organization. Warning at 80 %, refused at 100 %.
    org_daily_token_budget: int = Field(default=1_000_000, ge=0)
    org_monthly_token_budget: int = Field(default=20_000_000, ge=0)
    lawyer_verification_valid_months: int = Field(default=12, ge=1, le=120)  # verified items then need re-verification
    # Gemini: free tier, SYNTHETIC SAMPLE DATA ONLY (DOCS/providers.md); refused in production.
    gemini_api_key: SecretStr | None = None
    gemini_model: str | None = None
    # Second Gemini model, tried after GEMINI_MODEL keeps answering 429/503 (or fails);
    # e.g. gemini-2.5-flash. Unset = the chain skips gemini_fallback.
    gemini_fallback_model: str | None = Field(default=None, min_length=1)
    # Ordered LLM chain, e.g. "groq,openrouter,gemini,gemini_fallback". Providers without a key,
    # or not in LLM_APPROVED_PROVIDERS, are skipped. Unset: LLM_PROVIDER alone. The same chain
    # serves fact extraction, analysis, strategy, hearing reassessment and query rewriting.
    # 429/503/timeouts/invalid output move to the next provider at once, within the request
    # deadline (app.ai.structured); when every provider fails nothing is saved.
    llm_fallback_chain: str | None = None
    # Free-tier OpenAI-compatible providers: SYNTHETIC/PUBLIC DATA ONLY (DOCS/providers.md);
    # refused in production, like Gemini.
    groq_api_key: SecretStr | None = None
    groq_model: str = "openai/gpt-oss-120b"
    # gpt-oss models reason before answering and the reasoning counts against max_tokens; "low" keeps
    # the structured answer from being cut off. Sent only for openai/gpt-oss-* models.
    groq_reasoning_effort: Literal["low", "medium", "high"] = "low"
    groq_base_url: str = "https://api.groq.com/openai/v1"
    openrouter_api_key: SecretStr | None = None
    openrouter_model: str | None = None  # a ":free" model, e.g. nvidia/nemotron-3.5-super-vl:free
    openrouter_base_url: str = "https://openrouter.ai/api/v1"

    # Embeddings. e5_small_onnx (default): intfloat/multilingual-e5-small, ONNX int8, on this
    # server (no API key; model bundle from scripts/export_e5_small_onnx.py, E5_ONNX_DIR).
    # local / hf_api: intfloat/multilingual-e5-large (on this server / on the
    # Hugging Face API). gemini: GEMINI_EMBEDDING_MODEL on the Gemini API (uses
    # GEMINI_API_KEY). hf_api and gemini send text off the server: synthetic demo data
    # only, refused in production (DOCS/providers.md). The legal knowledge base must be
    # embedded with the same model: search refuses a mismatch with 503.
    embedding_provider: Literal["e5_small_onnx", "local", "hf_api", "gemini"] = "e5_small_onnx"
    # onnxruntime intra-op threads for e5_small_onnx query embedding (1 on the 512 MB Render box).
    e5_onnx_threads: int = Field(default=1, ge=1, le=64)
    # Load the query embedder at startup (Render: its one-time load peak then never
    # coincides with an OCR upload, and the first search is fast). Off by default (tests).
    preload_query_embedder: bool = False
    hf_api_token: SecretStr | None = None
    hf_api_timeout_seconds: float = Field(default=30, gt=0)
    gemini_embedding_model: str = Field(default="gemini-embedding-001", min_length=1)
    gemini_embedding_timeout_seconds: float = Field(default=30, gt=0)

    # Legal search and analysis rewrite each new query once with the LLM chain into
    # Bangla + English + keywords and fuse the results (app.rag.search.query_rewrite). With
    # no LLM configured, or if the call fails, the query is searched as typed.
    search_query_rewrite: bool = True
    search_rewrite_timeout_seconds: float = Field(default=8, gt=0, le=60)
    # An analysis rewrites all its fact statements in ONE call (a JSON list): longer output.
    analysis_rewrite_timeout_seconds: float = Field(default=20, gt=0, le=60)
    # After a 429/503 or timeout, skip rewriting (plain query, no wait) for this long.
    search_rewrite_cooldown_seconds: float = Field(default=60, ge=0, le=3600)

    # Analysis abstains when no retrieved provision reaches this cosine similarity (mock
    # reranker). Unset = the calibrated default for the embedding model, because
    # cosine scales differ between models; see DEFAULT_MIN_SIMILARITY.
    analysis_min_similarity: float | None = Field(default=None, ge=0, le=1)
    analysis_min_rerank_score: float = Field(default=0.1, ge=0, le=1)

    # Lawyer "Today / Priorities" workspace (app.priorities). In-app daily digest at this Dhaka hour;
    # SMS/email digests go through a provider later and stay off until one is approved.
    priority_weights: PriorityWeights = Field(default_factory=PriorityWeights)
    digest_enabled: bool = True
    digest_hour_dhaka: int = Field(default=8, ge=0, le=23)
    digest_sms_enabled: Literal[False] = False
    digest_email_enabled: Literal[False] = False

    @field_validator("llm_provider", mode="before")
    @classmethod
    def reject_mock_provider(cls, value: object) -> object:
        if isinstance(value, str) and value.strip().lower() == "mock":
            raise ValueError(MOCK_REFUSED)
        return value or None

    @model_validator(mode="after")
    def reject_mock_ai(self) -> "Settings":
        """The mock AI is gone from every runtime path: refuse it (and unknown names) at startup."""
        names = {n.strip().lower() for n in (self.llm_fallback_chain or "").split(",") if n.strip()}
        names |= {n.strip().lower() for n in self.llm_approved_providers.split(",") if n.strip()}
        if self.llm_provider:
            names.add(self.llm_provider)
        if "mock" in names:
            raise ValueError(MOCK_REFUSED)
        chain = {n.strip().lower() for n in (self.llm_fallback_chain or "").split(",") if n.strip()}
        unknown = chain - CHAIN_NAMES
        if unknown:
            raise ValueError(f"Unknown provider(s) in LLM_FALLBACK_CHAIN: {', '.join(sorted(unknown))}")
        return self

    @property
    def analysis_similarity_threshold(self) -> float:
        if self.analysis_min_similarity is not None:
            return self.analysis_min_similarity
        return DEFAULT_MIN_SIMILARITY[self.embedding_provider]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def secure_session_cookie(self) -> bool:
        if self.session_cookie_secure is not None:
            return self.session_cookie_secure
        return self.app_env == "production"
