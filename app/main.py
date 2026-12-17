"""Masarat Policy Assistant API.

Request path: Request -> Identify -> Validate -> Retrieve (eligible) ->
Select context -> Generate -> Check output -> Respond.
"""
import json
import logging
import re
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.checks import check_result
from app.config import get_settings
from app.context import select_context
from app.errors import ConfigurationError, InvalidInput, ServiceError
from app.identity import resolve_identity
from app.llm import get_adapter
from app.schemas import AskRequest, AskResponse, Citation

logger = logging.getLogger("masarat")
REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def log_event(**fields) -> None:
    """Structured log line. Never pass secrets, prompts or raw provider text."""
    logger.info(json.dumps(fields, default=str))


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    logging.basicConfig(level=s.log_level, format="%(message)s")
    app.state.ready, app.state.startup_error = False, None
    try:
        from app.retrieval import Retriever
        app.state.retriever = Retriever(s)
        app.state.adapter = get_adapter(s)
        app.state.ready = True
        log_event(event="startup", status="ready", env=s.app_env, provider=s.llm_provider,
                  model_route=s.model_route, encoder=app.state.retriever.encoder,
                  chunks=app.state.retriever.manifest["chunk_count"])
    except ServiceError as exc:
        app.state.startup_error = exc.category
        log_event(event="startup", status="not_ready", category=exc.category, detail=exc.detail)
    yield


app = FastAPI(title="Masarat Policy Assistant", version="1.0.0", lifespan=lifespan)


@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    incoming = request.headers.get("x-request-id", "")
    rid = incoming if REQUEST_ID_RE.match(incoming) else f"req-{uuid.uuid4().hex[:12]}"
    request.state.request_id = rid
    response = await call_next(request)
    response.headers["X-Request-ID"] = rid
    return response


def error_response(request: Request, exc: ServiceError) -> JSONResponse:
    rid = getattr(request.state, "request_id", "unknown")
    log_event(event="request", request_id=rid, path=request.url.path, category=exc.category,
              status=exc.status_code, detail=exc.detail)
    return JSONResponse(status_code=exc.status_code, headers={"X-Request-ID": rid},
                        content={"request_id": rid,
                                 "error": {"category": exc.category, "message": exc.message}})


@app.exception_handler(ServiceError)
async def service_error_handler(request: Request, exc: ServiceError):
    return error_response(request, exc)


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    return error_response(request, InvalidInput("schema_validation"))


@app.get("/health/live")
def live():
    """Liveness: the process is up. Never calls the model."""
    return {"status": "ok"}


@app.get("/health/ready")
@app.get("/health")
def ready(request: Request):
    """Readiness: index loaded, encoder matches, adapter configured. Never calls the model."""
    s = get_settings()
    if not request.app.state.ready:
        return JSONResponse(status_code=503, content={
            "status": "not_ready", "category": request.app.state.startup_error, "stage": s.service_stage})
    r = request.app.state.retriever
    return {"status": "ok", "stage": s.service_stage, "encoder": r.encoder,
            "index_chunks": r.manifest["chunk_count"]}


@app.post("/ask", response_model=AskResponse, response_model_exclude_none=True)
def ask(body: AskRequest, request: Request):
    s = get_settings()
    rid, started = request.state.request_id, time.perf_counter()
    if not request.app.state.ready:
        raise ConfigurationError(request.app.state.startup_error or "not_ready")

    # 1. Verified identity (before anything touches documents)
    who = resolve_identity(request.headers, s)

    # 2. Validate input before any retrieval or model call
    if not body.question:
        raise InvalidInput("blank_question")
    if len(body.question) > s.max_prompt_chars:
        raise InvalidInput("question_too_long")

    # 3. Retrieve eligible evidence, 4. select whole passages within budget
    hits = request.app.state.retriever.search(body.question, who.allowed_labels)
    selected, omitted, used = select_context(hits, s.context_budget_words)
    selected_ids = [h.chunk_id for h in selected]

    # 5. Generate, 6. check output
    result = check_result(request.app.state.adapter.generate(body.question, selected), selected_ids)

    by_id = {h.chunk_id: h for h in selected}
    citations = [Citation(chunk_id=c, document_id=by_id[c].metadata["document_id"],
                          version=by_id[c].metadata["version"], title=by_id[c].metadata["title"])
                 for c in result.citations]
    trace = {"retrieved_ids": [h.chunk_id for h in hits], "selected_chunk_ids": selected_ids,
             "omitted_chunk_ids": omitted, "budget_words": s.context_budget_words, "used_words": used}
    log_event(event="request", request_id=rid, user=who.user_id, roles=who.roles,
              category="none", outcome=result.status, cited=result.citations,
              latency_ms=round((time.perf_counter() - started) * 1000), **trace)
    return AskResponse(
        request_id=rid, outcome=result.status, answer=result.answer, citations=citations,
        grounded=result.status == "answered", model_used=result.model_used,
        trace=trace if s.debug_trace else None)
