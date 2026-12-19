# Local development

How to run Derham on a laptop (tested on an Apple Silicon Mac, 16 GB RAM,
Docker Desktop). The production `.env` is **not** usable as-is locally: this
page explains what changes and why.

## 1. One-time setup

```bash
brew install ollama            # host Ollama: embeddings always go through it
ollama serve &                 # or open the Ollama app
ollama pull nomic-embed-text   # ~270 MB, 768-dim, required for policies
```

Create `.env` from `.env.example` (`make setup-lite` does it) and apply the
local values below. `.env` and `.env.*` are gitignored; never commit them.

## 2. Local `.env`: what differs from production

| Variable | Production | Local | Why |
|---|---|---|---|
| `ENV` | `production` | `development` | `production` sets `Secure` cookies, which the browser drops over plain `http://localhost`, so login silently fails. |
| `ALLOWED_ORIGINS` | `https://derham.serveirc.com/` | `http://localhost:3001,http://localhost:3000` | CORS for the Vite dev server. |
| `BASE_URL` | `https://…/api` | `http://localhost:8000` | Backend is hit directly, no Caddy in front. |
| `API_ROOT_PATH` | `/api` | *(empty)* | Only needed when a proxy strips `/api`. |
| `VITE_API_BASE_URL` | `https://…/api` | `http://localhost:8000` | Frontend talks to the local API. |
| `JWT_SECRET`, `SECRET_KEY` | prod values | fresh `openssl rand -hex 32` | Don't let local tokens be valid in prod (or the reverse). |
| `MONGO_*`, `MINIO_ROOT_PASSWORD` | prod values | any local password | Local Docker volumes; keep `MONGO_URI` in sync with the password. Hosts stay `mongo`, `minio`, `qdrant`, `nats` (compose service names). |
| `QDRANT_URL` | `http://qdrant/` | `http://qdrant` | Same host; drop the trailing slash. |
| `INTEGRATION_ENCRYPTION_KEY` | prod key | a new Fernet key | The prod key only matters for decrypting prod's stored tokens. |
| `HUBSPOT_REDIRECT_URI` | `https://…/api/integrations/hubspot/callback` | `http://localhost:8000/integrations/hubspot/callback` | Must match the URL registered in the HubSpot app. |
| `GROQ_API_KEY`, `NVIDIA_NIM_API_KEY` | `PASTE_…_HERE` | *(empty)* | A placeholder is sent as a real key and gets a 401; empty reports "not configured" cleanly. |
| `LLM_FALLBACK_PROVIDER` | *(unset)* | `ollama` | Brev is usually unreachable locally (see below). |
| `OLLAMA_*` | *(unset)* | see `.env.example` | Embeddings need them regardless of `LLM_PROVIDER`. |

Generate a Fernet key with:

```bash
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

## 3. Run

```bash
./scripts/local-up.sh     # checks Docker + Ollama, starts the stack, waits, seeds policies, runs doctor
# or by hand:
make up && make seed
```

| | |
|---|---|
| Web app | http://localhost:3001 |
| API / Swagger | http://localhost:8000/docs |
| LLM status | http://localhost:8000/health/llm |
| MinIO console | http://localhost:9003 |
| Qdrant | http://localhost:6333/dashboard |

Free disk space matters: images, `uv sync` and `pnpm install` need a few GB,
and Docker Desktop quits when the Mac disk fills up. Check `docker system df`;
`docker builder prune` reclaims build cache.

## 4. Which LLM works locally

`GET /health/llm` tells you which provider is answering. Options, best first:

1. **Brev (`LLM_PROVIDER=brev`)**, the production setup. `BREV_LLM_BASE_URL`
   points at `host.docker.internal:8001`, which only answers when the
   `derham-llm` instance is running **and** a tunnel is open:
   `make brev-tunnel` (needs the `brev` CLI and access to the instance), or an
   SSH forward `ssh -N -L 8001:localhost:8000 <derham-llm host>`. Alternatively
   set `BREV_LLM_BASE_URL` to the instance's direct URL. `BREV_LLM_API_KEY` must
   be the key the vLLM server was started with (the prod one).
2. **Groq (`LLM_PROVIDER=openai-compatible`)**, the easiest laptop option: put
   a real key in `GROQ_API_KEY` (free tier at console.groq.com). No GPU or
   tunnel needed.
   **Vercel AI Gateway** works the same way (it speaks the OpenAI API):
   `GROQ_BASE_URL=https://ai-gateway.vercel.sh/v1`, `GROQ_API_KEY=<AI Gateway key>`,
   `GROQ_MODEL=meta/muse-spark-1.3` (or any `creator/model` slug). Avoid the
   `-contributor` model tiers for real contracts: they let the model vendor
   train on your inputs.
3. **Local Ollama fallback**: `ollama pull qwen2.5:7b` (4.7 GB) and set
   `OLLAMA_MODEL=qwen2.5:7b`. `qwen3:14b` (9.3 GB) froze a 16 GB Mac running
   Docker during a compliance check, so keep it for machines with 32 GB+. Used automatically when Brev is down and
   `LLM_FALLBACK_PROVIDER=ollama`.

Without any of these the app still runs (auth, uploads, editor, workflow), but
extraction, compliance, suggestions and chat return "LLM unavailable".

## 5. Known gaps

- **Embeddings are Ollama-only.** `backend/app/services/embedding.py` builds a
  keyless `OllamaClient(OLLAMA_BASE_URL)` and ignores `LLM_PROVIDER`. Policy
  import, seeding and compliance retrieval need `nomic-embed-text` reachable.
  The production box has no Ollama, so policy import there needs hosted
  embeddings wired in (any 768-dim model, or re-create the Qdrant collection
  for another size).
- **OCR** of scanned PDFs/images needs `NVIDIA_NIM_API_KEY`; DOCX, text PDFs
  and pasted text work without it.
- **AI Chat via Hermes** is an optional profile (`make hermes-up`); `/health/llm`
  reports it unreachable otherwise, which is expected.
