# Masarat Policy Assistant — Grounded RAG Service

A secure, grounded question-answering API for a fictional Saudi retail bank (amounts in SAR, Riyadh time, Sunday–Thursday business days). It answers customer
and staff policy questions from approved documents only, cites the passages it used,
respects document access by verified role, and says *insufficient evidence* instead of guessing.

**Stack:** FastAPI · ChromaDB (persistent) · ONNX all-MiniLM-L6-v2 encoder · OpenAI-compatible / Azure OpenAI ·
Docker · Azure Container Registry · Azure Container Apps · Key Vault · Managed Identity · Entra ID (Easy Auth) · Log Analytics · GitHub Actions

## Quick start (local, no API key needed)
```bash
python -m venv .venv && source .venv/bin/activate
make install
cp .env.example .env              # LLM_PROVIDER=fixture by default
make index                        # builds artifacts/chroma with MiniLM (downloads once)
make verify
make run                          # http://localhost:8000/docs
curl -s localhost:8000/ask -H "Authorization: Bearer local-customer-token-sara" \
     -H "Content-Type: application/json" -d '{"question":"What is the returned cheque fee?"}' | python -m json.tool
make test                         # offline tests
make eval                         # writes reports/verdict_ledger_*.csv
```

## Request path
`Request → Identify (verified) → Validate → Retrieve eligible (Chroma where-filter) → Select whole passages (budget) → Generate (JSON contract) → Check citations/blank → Respond (+ request ID)`

## Repository layout
| Path | Purpose |
|---|---|
| `app/` | Service code: config, schemas, identity, retrieval, context, llm adapter, checks, main |
| `scripts/ingest.py` | Builds the approved Chroma index + `index_manifest.json` (encoder, counts, checksums) |
| `scripts/verify_assets.py` | Pre-release asset check (alignment, checksums, encoder) |
| `scripts/run_eval.py` | Runs `data/eval/cases.jsonl`, writes the verdict ledger, enforces the deployment gate |
| `data/` | Fictional policy corpus, eval cases, LOCAL identity fixture |
| `Dockerfile`, `docker-compose.yml` | Packaging and local container run |
| `deploy/azure/` | Provision → secret → build/push → deploy → auth → smoke test → cleanup |
| `.github/workflows/ci-cd.yml` | Verify → Build → Publish → Deploy → Smoke test (OIDC) |

## Error contract
| Status | Category | Meaning |
|---|---|---|
| 400 | `invalid_input` | Blank, missing or overlong question |
| 401 | `unauthenticated` | No verified identity |
| 503 | `configuration` | Missing key, index or encoder mismatch |
| 504 | `provider_timeout` | Model call timed out — retry once |
| 502 | `provider_error` | Malformed/blank output or invalid citation |

Masarat Bank and all policy content are fictional and for training only.
