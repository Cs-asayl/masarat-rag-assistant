"""Service contract: request and response models."""
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class AskRequest(BaseModel):
    question: str = Field(..., description="Customer or staff question.")

    @field_validator("question")
    @classmethod
    def strip_question(cls, v: str) -> str:
        return v.strip()


class Citation(BaseModel):
    chunk_id: str
    document_id: str
    version: str
    title: str


class AskResponse(BaseModel):
    request_id: str
    outcome: Literal["answered", "insufficient_evidence"]
    answer: str
    citations: list[Citation]
    grounded: bool
    model_used: str
    trace: dict | None = None  # only populated when DEBUG_TRACE=true


class ErrorBody(BaseModel):
    category: Literal[
        "invalid_input", "unauthenticated", "configuration",
        "provider_timeout", "provider_error",
    ]
    message: str


class ErrorResponse(BaseModel):
    request_id: str
    error: ErrorBody
