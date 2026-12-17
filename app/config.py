"""Runtime configuration.

All values come from environment variables (or a local .env file that is never
committed). Secrets such as LLM_API_KEY are read here and never logged,
returned or written into the image.
"""
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- Service ---
    app_env: Literal["local", "dev", "test", "prod"] = "local"
    service_stage: str = "rag_v1"
    log_level: str = "INFO"
    debug_trace: bool = Field(False, description="Return selected chunk IDs in responses (local/test only).")

    # --- Model provider (generation) ---
    llm_provider: Literal["fixture", "openai", "azure_openai"] = "fixture"
    model_route: str = "fixture-model"
    llm_api_key: SecretStr | None = None
    llm_base_url: str | None = None          # OpenAI-compatible gateways
    azure_openai_endpoint: str | None = None
    azure_openai_api_version: str = "2024-10-21"
    llm_timeout_seconds: float = 20.0
    llm_max_output_tokens: int = 300
    fixture_fault: Literal["none", "timeout", "blank", "malformed"] = "none"

    # --- Retrieval (ChromaDB) ---
    chroma_path: str = "artifacts/chroma"
    chroma_collection: str = "masarat_policies"
    manifest_path: str = "artifacts/index_manifest.json"
    embedding_backend: Literal["minilm", "hash"] = "minilm"
    top_k: int = 5
    context_budget_words: int = 250
    max_prompt_chars: int = 500

    # --- Identity ---
    auth_mode: Literal["local_tokens", "easyauth"] = "local_tokens"
    local_tokens_file: str = "data/identity/local_tokens.json"
    role_access_map: dict[str, list[str]] = {"customer": ["public"], "staff": ["public", "staff"]}


@lru_cache
def get_settings() -> Settings:
    return Settings()
