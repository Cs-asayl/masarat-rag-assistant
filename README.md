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

```mermaid
flowchart TD
    A[User Request - POST /ask] --> B[Verify Identity]
    B --> C[Validate Question]
    C --> D[Retrieve Eligible Passages]
    D --> E[Select Context Within Budget]
    E --> F[Generate Answer]
    F --> G[Validate Answer and Citations]
    G --> H[Return Response with Request ID]
```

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

| HTTP Status | Error Category | Cause | Caller Action |
|---|---|---|---|
| 400 | invalid_input | Missing, blank or oversized question | Correct the input and resubmit |
| 401 | unauthenticated | Missing or invalid authentication | Sign in using the approved authentication method |
| 503 | configuration | Missing API key, unavailable index or encoder mismatch | Check the service configuration or contact the administrator |
| 504 | provider_timeout | The model provider exceeded the timeout | Retry once, then escalate with the request ID |
| 502 | provider_error | Blank or malformed response or invalid citation | Trace the request ID and investigate the provider response |


## Configuration and Secrets

| Setting | Type | Purpose |
|---|---|---|
| APP_ENV | Config | Application environment |
| SERVICE_STAGE | Config | Current service stage |
| LOG_LEVEL | Config | Logging level |
| DEBUG_TRACE | Config | Enable debugging information |
| LLM_PROVIDER | Config | Select the model provider |
| MODEL_ROUTE | Config | Model name or deployment route |
| LLM_API_KEY | Secret | Authenticate with the model provider |
| LLM_BASE_URL | Config | Model provider base URL |
| AZURE_OPENAI_ENDPOINT | Config | Azure OpenAI endpoint |
| AZURE_OPENAI_API_VERSION | Config | Azure OpenAI API version |
| LLM_TIMEOUT_SECONDS | Config | Maximum waiting time for the model |
| LLM_MAX_OUTPUT_TOKENS | Config | Maximum generated tokens |
| FIXTURE_FAULT | Config | Simulate model failures for testing |
| CHROMA_PATH | Config | Vector database storage path |
| CHROMA_COLLECTION | Config | ChromaDB collection name |
| MANIFEST_PATH | Config | Index manifest location |
| EMBEDDING_BACKEND | Config | Embedding model backend |
| TOP_K | Config | Number of retrieved passages |
| CONTEXT_BUDGET_WORDS | Config | Maximum context word count |
| MAX_PROMPT_CHARS | Config | Maximum question length |
| AUTH_MODE | Config | Authentication method |
| LOCAL_TOKENS_FILE | Config | Local authentication fixture path |
| ROLE_ACCESS_MAP | Config | Document permissions for each role |

## Service Contract Questions

### Why does /health never call the model?

The health endpoint checks whether the service is ready, the index is loaded, the encoder matches, and the model adapter is configured. It avoids calling the model to reduce latency, prevent unnecessary costs, and avoid dependency on external services during health checks.

### Why does a timeout return 504 and not insufficient_evidence?

A timeout is a technical failure where the model provider does not respond within the configured time limit. It returns HTTP 504. Insufficient evidence means the service completed the request successfully but the available evidence was not enough to answer the question. These outcomes must be distinguished to ensure correct error handling.

## M2 – Document Ingestion and Indexing

The persistent ChromaDB index was built from 17 policy documents,
producing 38 passages using the all-MiniLM-L6-v2 embedding model.

Each passage retains its source metadata for traceability.
The index manifest records the build timestamp, encoder, document
versions, chunk count, and SHA-256 source checksums.

### Verification Results

- Provenance unit test: Passed
- Indexed passages: 38
- Source documents: 17
- Asset verification: Passed
- Problems detected: None

### Why rebuild the index from scratch?

Rebuilding the index from scratch ensures that it matches the source
documents, prevents leftover passages from deleted or modified files,
and supports reproducibility and reliable verification.

## M3 – Retrieve Eligible Evidence

Metadata filtering is applied inside the ChromaDB query before
ranking to retrieve only current and authorized passages.

### Startup Checks

- Verified that the index manifest exists.
- Confirmed that the embedding backend matches the index.
- Confirmed that the collection and manifest contain 38 passages.

### Retrieval Test Results

The filter unit test passed successfully.

For the returned cheque fee question, the unfiltered search
ranked the superseded v2.0 policy first. After filtering,
the current v3.0 policy ranked first, and restricted passages
were excluded.

For the fee reversal query:

- Customer: 5 public passages and 0 staff-only passages.
- Staff: 3 public passages and 2 staff-only passages.
- Both searches returned only current documents.

### Why filter before ranking?

Filtering before ranking prevents unauthorized or outdated
passages from entering retrieval results, prompts and traces.
It also ensures that the top-ranked results are selected
from eligible documents.

## M4 – Context Selection

The context selection function keeps complete passages in ranking
order while respecting the word budget. Passages that do not fit
are omitted and their IDs are recorded.

### Unit Test

The context selection test passed successfully.

| Word Budget | Selected Passages | Used Words |
|---|---|---|
| 80 | 1 | 60 |
| 250 | 3 | 242 |

### API Experiment – C04

Question: Are branches open on Saturday?

| Metric | Budget 40 | Budget 250 |
|---|---|---|
| Retrieved passages | 5 | 5 |
| Selected passages | 1 | 5 |
| Omitted passages | 4 | 0 |
| Used words | 36 | 150 |
| Outcome | Answered | Answered |
| Grounded | True | True |

Both experiments returned the correct answer using the fixture model.
The first passage contained the complete answer in 36 words,
so it fitted within both budgets.

A smaller budget can exclude important evidence and affect answer
quality. The original budget was restored to 250 words after testing.

### Why keep whole passages?

Truncating a passage may remove important conditions or exceptions
and change the meaning of a banking policy.

### Why use tokens in production?

Word counts provide a simple approximation of context size.
Production systems use token counts because language models process
text as tokens, and a single word may contain multiple tokens.
Token counting provides more accurate control over context limits
and generation costs.

## M5 – Grounded Prompt and Output Parsing

The service separates trusted system instructions from user
questions and retrieved evidence. Each evidence passage is
labelled with its chunk ID and document version.

The model output is parsed and validated to ensure that it
contains a valid status, an answer string and a list of citations.

### Test Results

- Prompt separation: 1 passed.
- Malformed output handling: 4 passed.
- Fenced JSON parsing: 1 passed.
- OpenAI adapter tests: 2 passed.

All eight tests passed using local testing without a live API key.

### Model Adapters

FixtureAdapter simulates model responses and failures locally.

OpenAIAdapter handles communication with OpenAI-compatible
providers and processes their responses.

### Timeout and Retry Handling

The default timeout is 20 seconds. Automatic SDK retries are
disabled using max_retries=0 so the service controls retry
decisions and avoids unexpected delays and additional costs.
Provider timeouts are mapped to HTTP 504.

## M6 – Output Checks

The service validates model responses before returning them
to the user.

- Rejects blank answers when the outcome is answered.
- Rejects answers with missing or invalid citations.
- Ensures citations belong to the selected evidence.
- Clears answers and citations when evidence is insufficient.
- Returns HTTP 502 for invalid model outputs.

### Test Results

- Unit tests: 3 passed.
- API and adapter tests: 2 passed.
- Total: 5 passed.

### Why does a valid citation ID still not prove the claim?

A valid citation ID confirms that the referenced passage was
included in the selected evidence. However, the model may
misinterpret the passage, omit important conditions, or generate
unsupported claims. For example, a policy stating that selected
mall branches open on Saturday does not mean that all branches
are open. Claim review is necessary to verify that each statement
is supported by the cited evidence.

## M7 – Trusted Identity and Document Access

The service verifies user identity before retrieving documents.
Access permissions are determined by verified roles.

- Customers can access public documents only.
- Staff can access public and staff-only documents.
- Missing authentication returns HTTP 401.
- Caller-provided role headers are ignored.

### Authentication and Authorization

Authentication verifies who the user is.
Authorization determines which documents the user can access.

### Why trust X-MS-CLIENT-PRINCIPAL only with Easy Auth?

This header can be trusted only when Azure Easy Auth is enabled
and all application traffic passes through its authentication
boundary. Otherwise, callers could supply forged identity
headers and gain unauthorized access.

### Test Results

- Identity and access control tests: 4 passed.
- Full test suite: 27 passed.
- Failed tests: 0.
- Execution time: 5.58 seconds.

All tests were executed locally using test fixtures and
a simulated OpenAI-compatible server.



## M8 – Service Evaluation and Verdict Ledger

The service was evaluated using a fixture model, simulated
provider failures, and a live GPT-4o mini model through OpenRouter.

### Evaluation Results

| Evaluation | Pass | Rework | Not Observed | Blockers |
|---|---:|---:|---:|---:|
| Fixture Model | 10 | 1 | 1 | 0 |
| Timeout Simulation | 1 | 0 | 0 | 0 |
| Live Model | 11 | 0 | 1 | 0 |

### Findings and Rework

C02 received a Rework verdict during fixture evaluation because
the answer omitted the SAR 5,000 average balance waiver condition.

The proposed fix was to include both the monthly fee and its
waiver condition. The live model returned both facts correctly.

C12 was evaluated separately using a simulated timeout and
correctly returned HTTP 504 with provider_timeout.

### Claim Review

Answered cases were reviewed against their cited source passages.
The review included supporting source quotations and identified
missing conditions and incomplete answers.

### Request ID Tracing

| Request ID | Role | HTTP | Outcome | Citation | Latency |
|---|---|---|---|---|---|
| eval-c02 | Customer | 200 | answered | PUB-002-v3.0-S1 | 1374 ms |
| eval-c07 | Staff | 200 | answered | STF-001-v1.4-S1 | 1524 ms |
| eval-c10 | Anonymous | 401 | unauthenticated | None | N/A |

#### Log Evidence

- eval-c02: Customer request successfully answered using
  the current fee policy. Five passages were selected,
  using 127 of 250 available words.

- eval-c07: Authorized staff request successfully retrieved
  internal fee reversal information. Five passages were
  selected, using 148 of 250 available words.

- eval-c10: The request was rejected due to a missing bearer
  token before document retrieval or model generation.

### Deployment Gate

No blockers were detected during the evaluation runs.
The timeout scenario was verified separately.
The live evaluation passed all 11 regular cases.

### Evaluation Reports

- verdict_ledger_20261217-164609_reviewed.csv
- verdict_ledger_fault_20261220-072932_reviewed.csv
- verdict_ledger_20261220-075028_reviewed.csv


## M9 — Docker Containerization

### Objective

Package the Masarat RAG service into a portable Docker image
with reproducible dependencies, a persistent ChromaDB index,
and secure runtime configuration.

### Build Configuration

- Base image: python:3.12-slim
- Platform: linux/amd64
- Image name: masarat-rag:m9
- Image ID: sha256:06f09c53bf53ba2916c02474d424749746f25d6cabc73feaaa8d7df106b0980b
- Image size: 1.19 GB (1,188,086,915 bytes)
- Content size: 342 MB
- Runtime user: app (UID 10001)
- Local port: 8001
- Container port: 8000

### Build Issue and Resolution

The initial Docker build failed during document ingestion because
the installed tokenizers package lacked enable_truncation.

The issue was resolved by pinning tokenizers==0.21.4 in
requirements.txt, matching the working local environment.

The subsequent Docker build completed successfully.

### Health Verification

- Status: ok
- Stage: rag_v1
- Encoder: chroma-onnx/all-MiniLM-L6-v2
- Indexed passages: 38

### Security Verification

The container runs as a non-root user.

Command: docker exec masarat id

Output:
uid=10001(app) gid=10001(app) groups=10001(app)

- The .env file is excluded through .dockerignore.
- Local identity files are mounted read-only at runtime.
- Docker history and image inspection showed no matches
  for the OpenRouter key prefix or LLM_API_KEY assignment.
- The container evaluation used the fixture provider.

### Evaluation Results

| Verdict | M8 Local Fixture | M9 Docker Fixture |
|---------|------------------|-------------------|
| Pass | 10 | 10 |
| Rework | 1 | 1 |
| Not observed | 1 | 1 |
| Blockers | 0 | 0 |

The container evaluation reproduced the M8 fixture verdicts.

C02 retained the partial answer missing the SAR 5,000 condition.
C12 requires a separate simulated timeout evaluation.

### Image vs Container

A Docker image is a packaged template containing the application,
dependencies, embedding model and approved document index.

A container is a running instance of that image with its own
runtime configuration and process.

### Build Time vs Runtime

Build time:
- Install pinned dependencies.
- Copy application code and policy documents.
- Create the non-root user.
- Download the embedding model and build the ChromaDB index.

Runtime:
- Configure the model provider and authentication mode.
- Supply secrets when required.
- Mount local identity files for testing.
- Start FastAPI and serve incoming requests.





















Masarat Bank and all policy content are fictional and for training only.
