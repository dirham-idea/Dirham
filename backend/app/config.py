from dataclasses import dataclass
import os
from pathlib import Path
from typing import Optional
from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

dotenv_path = Path(__file__).parent.parent.parent / ".env"
if dotenv_path.exists():
    print(f"Loading environment variables from: {dotenv_path}")
    load_dotenv(dotenv_path)
else:
    print("Warning: .env file not found at expected path.")


@dataclass
class OCRConfig:
    """Configuration for OCR processing."""
    tesseract_path: Optional[str] = None
    dpi: int = 300
    psm_mode: int = 6  
    language: str = 'eng+ara'
    min_text_length: int = 50 


@dataclass
class ExtractionConfig:
    """Configuration for document extraction."""
    output_dir: Path = Path("./extracted_data")
    supported_formats: tuple = ('.pdf', '.docx', '.doc')
    save_intermediate: bool = False

class Config:
    """Main configuration class."""
    
    def __init__(self):
        self.ocr = OCRConfig()
        self.extraction = ExtractionConfig()
        self._load_from_env()

    def _load_from_env(self):
        """Load configuration from environment variables."""
        output_dir = os.getenv('OUTPUT_DIR')
        if output_dir:
            self.extraction.output_dir = Path(output_dir)

    def validate(self) -> bool:
        """Validate configuration."""
        return True

    @classmethod
    def from_dict(cls, config_dict: dict) -> 'Config':
        """Create config from dictionary."""
        config = cls()

        if 'ocr' in config_dict:
            for key, value in config_dict['ocr'].items():
                if hasattr(config.ocr, key):
                    setattr(config.ocr, key, value)

        if 'extraction' in config_dict:
            for key, value in config_dict['extraction'].items():
                if hasattr(config.extraction, key):
                    setattr(config.extraction, key, value)
        
        return config


_config_instance: Optional[Config] = None


def get_config() -> Config:
    """Get or create global config instance."""
    global _config_instance
    if _config_instance is None:
        _config_instance = Config()
        _config_instance.validate()
    return _config_instance


def set_config(config: Config):
    """Set global config instance."""
    global _config_instance
    _config_instance = config

class Settings(BaseSettings):
    ALLOWED_ORIGINS: str = "*"
    QDRANT_URL:str
    QDRANT_GRPC_PORT:int
    QDRANT_STORAGE_PATH:str="/qdrant/storage"
    @property
    def allowed_origins_list(self) -> list[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]
    MINIO_HOST: str 
    MINIO_PORT: int 
    MINIO_ROOT_USER: str 
    MINIO_ROOT_PASSWORD: str 
    SECRET_KEY: str = "your-very-secret-key"
    PASSWORD_RESET_TOKEN_EXPIRES: int = 3600  # 1 hour
    BASE_URL: str = "http://localhost:8000"
    # Public subpath the API is served under when a single domain fronts
    # both apps (nginx strips it before proxying). Empty = served from /.
    API_ROOT_PATH: str = ""
    notificationMessage: str = "You have a new notification."
    GOOGLE_CLIENT_ID: str = "1054139531486-amoevmmhnalq2s33lnhuk89qju7430i5.apps.googleusercontent.com"
    TESSERACT_PATH: Optional[str] = None 
    OCR_LANGUAGE: str = "eng+ara" 
    OCR_DPI: int = 300 
    MAX_UPLOAD_SIZE: int = 50 * 1024 * 1024  # 50MB
    ALLOWED_EXTENSIONS: list = [".pdf", ".docx", ".doc", ".jpg", ".jpeg", ".png", ".webp", ".heic", ".bmp", ".tiff"]
    UPLOAD_TEMP_DIR: str = "/tmp/contract_uploads"
    CHROMA_PERSIST_DIR: str = "./data/chroma"
    # FR-COL-08: SQLite-per-contract Yjs update log (pycrdt-websocket's
    # SQLiteYStore) — durable persistence for live collaborative sessions
    # so a backend restart doesn't lose edits made since the last checkpoint
    # save. Single-process only; cross-replica room broadcast is #86.
    COLLAB_STORE_DIR: str = "./data/collab"
    CHROMA_COLLECTION_NAME: str = "contract_templates"
    LLM_PROVIDER: str = "ollama"
    # ollama | none — who every agent falls back to when LLM_PROVIDER's
    # primary is unreachable (FR-AI-11). "ollama" is the default so a
    # Brev-configured deploy never goes fully dark; "none" surfaces a
    # typed LLMUnavailable instead of silently degrading (NFR-01).
    LLM_FALLBACK_PROVIDER: str = "ollama"
    OPENAI_API_KEY: Optional[str] = None
    ANTHROPIC_API_KEY: Optional[str] = None
    GOOGLE_API_KEY: Optional[str] = None
    GROQ_API_KEY: Optional[str] = None
    OPENAI_MODEL: str = "gpt-4-turbo-preview"
    ANTHROPIC_MODEL: str = "claude-sonnet-4-5-20250929"
    GOOGLE_MODEL: str = "gemini-pro"
    GROQ_MODEL: str = "openai/gpt-oss-120b"
    GROQ_BASE_URL: str = "https://api.groq.com/openai/v1"
    # The fast role (classifier, jurisdictions, law-domain routing, summaries,
    # suggestions) on openai-compatible. Unset = GROQ_MODEL. A reasoning
    # model there made a 1-page upload spend minutes on small JSON reads.
    GROQ_FAST_MODEL: Optional[str] = None
    # Send each call site's LLM_REASONING_* as the OpenAI `reasoning_effort`
    # (off -> "none"). Without it a reasoning model behind the gateway thinks
    # at its own default on every call, even where the setting says "off".
    # Turn off for a provider that rejects the parameter.
    GROQ_REASONING_EFFORT: bool = True
    OLLAMA_BASE_URL: str = "http://host.docker.internal:11434"
    NATS_URL: str = "nats://nats:4222"
    OLLAMA_MODEL: str = "qwen3:14b"
    # Suggestions run on a tight interactive loop while a writer is actively
    # drafting, so favor latency over the larger model used elsewhere
    # (extraction/compliance, which run once per submission, not per keystroke
    # pause). Measured comparable output quality at ~2x the throughput.
    SUGGESTIONS_OLLAMA_MODEL: str = "qwen2.5:7b"
    # Ollama's context window. Its small default silently drops the start of
    # a longer prompt instead of failing (#45).
    OLLAMA_NUM_CTX: int = 16384
    # Pages of a scan sent to the OCR service at the same time.
    OCR_CONCURRENCY: int = 4
    # Clause extraction jobs the worker runs at once, in their own lane
    # beside the one-at-a-time compliance lane (app/worker.py).
    EXTRACTION_CONCURRENCY: int = 2
    # Compliance checks (and policy discovery) at once in the worker. 0 = auto:
    # 1 on a local Ollama (one model on one machine), 3 on Brev or a hosted
    # API, whose servers batch concurrent requests.
    COMPLIANCE_JOB_CONCURRENCY: int = 0
    # LLM calls one check makes at once (its agents, and each agent's own
    # batches). 0 = auto: 1 on Ollama, 4 elsewhere. vLLM on Brev serves up to
    # 8 sequences together, so calls made one by one leave the GPU idle.
    LLM_PARALLEL_CALLS: int = 0
    # Same model as EMBED_MODEL on Brev, so Ollama's dense vectors live in the
    # same space and can stand in for Brev's when it is down (FR-LAW-01).
    OLLAMA_EMBED_MODEL: str = "bge-m3"
    NVIDIA_NIM_API_KEY: Optional[str] = None

    # --- Embeddings + reranker (bge-m3, FR-LAW-01) ---------------------------
    # brev | ollama. Unset follows LLM_PROVIDER: brev when the LLM is on Brev,
    # otherwise local Ollama (dense only — Ollama has no sparse/rerank head).
    EMBED_PROVIDER: Optional[str] = None
    # One vLLM pooling server per task on the Brev instance (vLLM serves one
    # pooling task per process since v0.21), each behind its own tunnel port.
    EMBED_DENSE_URL: str = "http://host.docker.internal:8002"
    EMBED_SPARSE_URL: str = "http://host.docker.internal:8003"
    RERANK_URL: str = "http://host.docker.internal:8004"
    EMBED_MODEL: str = "bge-m3"
    RERANK_MODEL: str = "bge-reranker-v2-m3"
    EMBED_DIM: int = 1024
    # bge-m3 / bge-reranker-v2-m3 context, in tokens. Longer texts are cut to fit
    # (as the models do natively) instead of the vLLM servers refusing them.
    EMBED_MAX_TOKENS: int = 8192
    EMBED_TIMEOUT: int = 60
    POLICY_COLLECTION: str = "template_clauses_bge_m3"
    # Selected policies in compliance checks (#46): searched per contract
    # clause, top POLICY_TOP_K_PER_CLAUSE each, at most POLICY_CONTEXT_MAX_CLAUSES.
    POLICY_TOP_K_PER_CLAUSE: int = 3
    POLICY_CONTEXT_MAX_CLAUSES: int = 20
    # The Journal Officiel corpus (#41): ~480k index entries + full-text chunks.
    JO_COLLECTION: str = "jo_corpus_bge_m3"
    # The real Journal Officiel page behind a citation (FR-LAW-18): the PDF is
    # fetched from these hosts only (never a URL from elsewhere, SSRF), kept on
    # disk, and its page rendered as an image with the quote highlighted.
    JO_PAGE_HOSTS: str = "www.joradp.dz,joradp.dz"
    JO_PAGE_CACHE_DIR: str = "/tmp/derham-jo-pages"
    JO_PAGE_MAX_BYTES: int = 60_000_000
    JO_PAGE_TIMEOUT: int = 60
    # Law library articles (#24): one point per article version and language.
    LAW_COLLECTION: str = "law_articles_bge_m3"
    # Law in compliance checks (#25, FR-LAW-05). Contracts have no
    # jurisdiction field yet (#18), so every check uses LAW_JURISDICTION.
    LAW_RETRIEVAL_ENABLED: bool = True
    LAW_JURISDICTION: str = "DZ"
    # FR-FIELD-02 (#49): a clause whose best domain the router scores below
    # this goes to every candidate domain instead of the one it guessed.
    LAW_ROUTING_MIN_CONFIDENCE: float = 0.6
    # FR-FIELD-04/NFR-05 (#50): law domains analysed at once. Honored only on
    # brev / openai-compatible (vLLM batches parallel requests); Ollama always
    # runs one domain at a time.
    LAW_DOMAIN_CONCURRENCY: int = 1
    LAW_TOP_K_PER_CLAUSE: int = 3
    LAW_CONTEXT_MAX_ARTICLES: int = 12
    # Law graph (#23, FR-LAW-03). Internal network only; unset password
    # disables the graph instead of failing startup (services/law_graph.py).
    NEO4J_URI: str = "bolt://neo4j:7687"
    NEO4J_USER: str = "neo4j"
    NEO4J_PASSWORD: Optional[str] = None
    NEO4J_DATABASE: str = "neo4j"
    NEO4J_TIMEOUT: float = 5.0
    # Hybrid retrieval (#22, FR-LAW-02): dense + sparse fused with RRF this many
    # deep, reranked, then kept at or above RETRIEVAL_MIN_SCORE (the reranker's
    # 0–1 relevance), at most RETRIEVAL_TOP_K. The cut-off is deliberately low
    # (drops clear noise only) until it is tuned on the gold set (#12).
    RETRIEVAL_CANDIDATES: int = 20
    RETRIEVAL_TOP_K: int = 8
    RETRIEVAL_MIN_SCORE: float = 0.02

    # --- NVIDIA Brev (vLLM, OpenAI-compatible) ------------------------------
    # The org's own GPU instance, reached through `brev port-forward`
    # (see scripts/brev.sh). Never printed/logged (NFR-03) — see
    # api/health.py, which reports reachability only, never the key.
    BREV_LLM_BASE_URL: str = "http://host.docker.internal:8001/v1"
    BREV_LLM_API_KEY: Optional[str] = None
    BREV_LLM_MODEL: str = "qwen3.8-27b"
    # Thinking calls on the cheapest (a6000) tier are slower than the
    # general LLM_TIMEOUT, so Brev gets its own ceiling.
    BREV_LLM_TIMEOUT: int = 300
    # Most thinking tokens a call may spend per LLM_REASONING_* level before
    # it must answer (vLLM thinking_token_budget). Normal law and compliance
    # calls think 1-4k tokens; a looping one ran past 20k. 0 = no cap.
    BREV_THINKING_BUDGET_LOW: int = 4096
    BREV_THINKING_BUDGET_MEDIUM: int = 8192
    BREV_THINKING_BUDGET_XHIGH: int = 16384
    # A cached GET /v1/models probe (services/llm.py) uses this TTL so a
    # known-down Brev doesn't pay a connect timeout on every single call.
    BREV_HEALTH_PROBE_TTL: int = 30

    # Per-call-site reasoning effort sent as chat_template_kwargs to Qwen3.8
    # (off | low | medium | xhigh). Ignored by Ollama (which always runs
    # with think: False) — only meaningful for LLM_PROVIDER=brev.
    LLM_REASONING_EXTRACTION: str = "off"
    # Clause extraction (#45): below this share of the document inside
    # clauses, extraction fails (a safety net: clauses are cut from the
    # source, so text is only lost by a bug). Unnumbered documents go to the
    # LLM in windows of at most EXTRACTION_WINDOW_CHARS.
    EXTRACTION_MIN_COVERAGE: float = 0.8
    EXTRACTION_WINDOW_CHARS: int = 12000
    # Review rounds (FR-REV-03, #78): a clause of the new version is the
    # same clause, modified, when its text (and heading) is at least this
    # similar to one of the previous version (difflib ratio, 0..1).
    ROUND_CLAUSE_MATCH_THRESHOLD: float = 0.6
    LLM_REASONING_CLASSIFIER: str = "off"
    LLM_REASONING_SUGGESTIONS: str = "off"
    # Compliance + tariff agents. Measured on Brev on a 10-clause BTP
    # subcontract, one call: medium 144 s / 12 findings, low 93 s / 9 (every
    # blocking one kept: approval, pay-when-paid, retention, copy to the
    # contracting authority), off 15 s / 3 (misses too much).
    LLM_REASONING_COMPLIANCE: str = "low"
    # Contract facts (FR-LAW-13, #4): reading values off clauses. "off" on
    # Brev was faster than "low" (17 s vs 26 s on an Arabic CDD) and kept the
    # values in the contract's language ("low" translated them to English).
    LLM_REASONING_FACTS: str = "off"
    # Dirham Lawyer intake (first meeting notes -> highlights + facts): a
    # reading task with quotes checked in code, like facts.
    LLM_REASONING_INTAKE: str = "off"
    # The lawyer app's live interview reader (runs every few seconds: keep it fast).
    LLM_REASONING_LIVE: str = "off"
    # openai-compatible only: a faster gateway model for the live reader (unset: GROQ_MODEL).
    LIVE_LLM_MODEL: Optional[str] = None
    # Speech to text for the lawyer's meeting recordings (Dirham Avocat):
    # Whisper served by vLLM on the Brev instance (OpenAI-compatible
    # /v1/audio/transcriptions), tunnelled to :8005 by `make brev-tunnel`.
    # Same key as the Brev LLM. No fallback: a dead transcriber fails the job.
    # elevenlabs (Scribe, hosted) | whisper (the OpenAI-compatible server at ASR_URL).
    # Unset picks elevenlabs when ELEVEN_LABS_API_KEY is set, else whisper.
    ASR_PROVIDER: Optional[str] = None
    ELEVEN_LABS_API_KEY: Optional[str] = None
    ELEVENLABS_ASR_MODEL: str = "scribe_v2"
    # The lawyer voice agent of the lawyer app's demo (ElevenLabs Agents).
    ELEVENLABS_DEMO_AGENT_ID: Optional[str] = None
    ASR_URL: str = "http://host.docker.internal:8005/v1"
    ASR_MODEL: str = "whisper-large-v3-turbo"
    ASR_TIMEOUT: int = 300
    # A recording above this is refused at upload (Whisper is fed whole files).
    ASR_MAX_MB: int = 25
    # Legal reasoning + mandatory-elements checklist (FR-LAW-14/15, #10):
    # real legal judgment over the retrieved articles. On the same contract
    # low gave the same verdicts as medium (1 void, 7 ok) in 32 s vs 49 s.
    LLM_REASONING_LAW: str = "low"
    # Requirement check (FR-REV-06, #80): did the new version do what the
    # owner asked. Short structured answers, quotes verified in code.
    LLM_REASONING_REQUIREMENTS: str = "low"
    # Contract jurisdictions (FR-COMP-09, #18): governing law, parties' countries,
    # place of performance and forum, read in the extraction job on the fast model.
    LLM_REASONING_JURISDICTION: str = "off"
    LLM_REASONING_ROUTING: str = "off"
    LLM_REASONING_LAW_SUMMARY: str = "off"  # law aggregator's reviewer summary (FR-FIELD-06)  # law coordinator's clause → domain classification (FR-FIELD-02)
    # Clause + article text per reasoning call; a clause always fits alone.
    LEGAL_REASONING_BATCH_CHARS: int = 8000
    # Reasoning/checklist calls in flight at once. 0 = LLM_PARALLEL_CALLS
    # (1 on a local Ollama, which runs one at a time).
    LEGAL_REASONING_CONCURRENCY: int = 0
    # Contract text per checklist call; longer contracts are read in windows.
    LEGAL_CHECKLIST_WINDOW_CHARS: int = 24000
    LLM_REASONING_REGENERATION: str = "low"
    # Drafting policies from fetched pages is paraphrase, not judgement.
    LLM_REASONING_DISCOVERY: str = "off"
    # FR-POL-06 (#16): the only hosts policy discovery reads, per country
    # (ISO code). "*.gov.dz" is any subdomain of gov.dz; a plain host also
    # matches its subdomains (www.). "EU" applies to every member state.
    # Override with JSON, e.g. POLICY_SOURCE_ALLOWLIST='{"DZ": ["joradp.dz"]}'.
    POLICY_SOURCE_ALLOWLIST: dict[str, list[str]] = {
        "DZ": ["joradp.dz", "*.gov.dz", "mjustice.dz"],
        "FR": ["legifrance.gouv.fr", "*.gouv.fr"],
        "DE": ["gesetze-im-internet.de", "*.bund.de"],
        "EU": ["eur-lex.europa.eu"],
    }
    # AI Chat answers from tool results; a little thinking helps it pick
    # the right tool without making every turn slow.
    LLM_REASONING_CHAT: str = "low"

    # --- Brev instance lifecycle (scripts/brev.sh only; the app never reads
    # these — they exist so .env is the single source of truth) -----------
    BREV_PROFILE: str = "a100"
    BREV_INSTANCE_NAME: str = "derham-llm"
    BREV_HF_MODEL: str = "Qwen/Qwen3.8-27B-FP8"
    BREV_HF_REVISION: str = "017b9c7af6b5689d5dd426a76e0bc077eb5ca20a"
    BREV_VLLM_IMAGE: str = "vllm/vllm-openai:v0.29.0"
    BREV_IDLE_MINUTES: int = 30
    BREV_MAX_HOURS: int = 12
    BREV_BUDGET_USD: int = 100

    # --- AI Chat: Hermes Agent + MCP bridge (FR-AI-10, #62) -----------------
    # Hermes runs as its own service (docker-compose `hermes`, optional
    # profile) and is reached over its OpenAI-compatible API server. It is
    # never trusted with unscoped data: every request carries a short-lived
    # identity token (services/mcp_identity.py) that our MCP bridge
    # (services/mcp_bridge.py, mounted at /mcp-bridge) re-verifies on every
    # tool call, exactly like require_contract_role does for the REST API.
    HERMES_BASE_URL: str = "http://hermes:8642/v1"
    HERMES_API_KEY: Optional[str] = None
    HERMES_MODEL: str = "hermes"
    HERMES_TIMEOUT: int = 120
    # Header name Hermes is configured (its own config.yaml, see
    # scripts/hermes/config.yaml.template) to copy from our inbound request
    # onto its outbound MCP tool calls to our bridge.
    MCP_IDENTITY_HEADER: str = "X-Derham-Identity"
    LLM_TEMPERATURE: float = 0.1
    LLM_MAX_TOKENS: int = 2000
    # Applied as the model-level request timeout in services/llm.py.
    # 150s matches the compliance agents' measured worst case (~131s under
    # normal load, see services/compliance_check.py) — the slowest agent in
    # the fleet. Cheaper/faster calls (suggestions, classification) just get
    # a generous ceiling instead of no timeout at all.
    LLM_TIMEOUT: int = 150
    # Seconds to open a connection to Ollama (agents and embeddings) before
    # giving up on it. Kept short so an absent fallback fails fast instead of
    # eating LLM_TIMEOUT / EMBED_TIMEOUT.
    LLM_CONNECT_TIMEOUT: float = 5.0
    EMBEDDING_DIMENSION: int = 384
    MONGO_URI: str = Field(default=...)
    MONGO_DB: str = Field(default=...)
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    JWT_ALGORITHM: str = "HS256"
    JWT_SECRET: str = Field(default=...)
    ENV: str = Field(default="development")
    # DEMO DATA: lets the Settings page seed/remove the scripted Batimed demo
    # (POST/DELETE /demo/seed, same code as `make seed-demo`/`unseed-demo`).
    # On by default, production included (each user loads and removes only
    # their own demo); false hides the Settings card and refuses the endpoints.
    DEMO_SEED_ENABLED: bool = True
    # Legacy/unused integrations — optional so a fresh clone boots from .env.example.
    MAILJET_API_KEY: Optional[str] = None
    MAILJET_SECRET_KEY: Optional[str] = None
    MAIL_FROM_ADDRESS: Optional[str] = None
    ZR_EXPRESS_TOKEN: Optional[str] = None
    ZR_EXPRESS_KEY: Optional[str] = None
    GOOGLE_EMBEDDING_API_KEY: Optional[str] = None
    EMBEDDING_MODEL:str="gemini-embedding-001"
    # --- Integrations (FR-INT, #20) --------------------------------------
    # Fernet key encrypting integration secrets (webhook signing secrets,
    # HubSpot OAuth tokens) at rest. If unset, a random key is generated at
    # process startup (services/integrations/crypto.py) — fine for dev, but
    # it means stored credentials become undecryptable after a restart, so
    # production must set a real one: `python -c "from cryptography.fernet
    # import Fernet; print(Fernet.generate_key().decode())"`.
    INTEGRATION_ENCRYPTION_KEY: Optional[str] = None
    HUBSPOT_CLIENT_ID: Optional[str] = None
    HUBSPOT_CLIENT_SECRET: Optional[str] = None
    HUBSPOT_REDIRECT_URI: str = "http://localhost:8000/integrations/hubspot/callback"
    model_config = SettingsConfigDict(
        case_sensitive=True,
        extra="allow",
    )


settings = Settings()

# conf = ConnectionConfig(
#     MAIL_USERNAME=settings.MAILJET_API_KEY,
#     MAIL_PASSWORD=settings.MAILJET_SECRET_KEY,
#     MAIL_FROM=settings.MAIL_FROM_ADDRESS,
#     MAIL_PORT=587,
#     MAIL_SERVER="in-v3.mailjet.com",
#     MAIL_STARTTLS=True,
#     MAIL_SSL_TLS=False,
#     USE_CREDENTIALS=True,
# )