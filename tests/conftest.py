"""Shared fixtures: build a hash-encoder index in a temp dir and start the app
with the offline fixture model. No network, no API key required."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CUSTOMER = {"Authorization": "Bearer local-customer-token-sara"}
STAFF = {"Authorization": "Bearer local-staff-token-faisal"}


@pytest.fixture(scope="session")
def index_dir(tmp_path_factory):
    out = tmp_path_factory.mktemp("artifacts")
    env = dict(os.environ, EMBEDDING_BACKEND="hash")
    subprocess.run([sys.executable, "-m", "scripts.ingest", "--raw", str(ROOT / "data/raw"),
                    "--out", str(out), "--backend", "hash"], cwd=ROOT, env=env, check=True)
    return out


@pytest.fixture
def make_client(index_dir, monkeypatch):
    from fastapi.testclient import TestClient

    def _make(**overrides):
        env = {
            "EMBEDDING_BACKEND": "hash", "LLM_PROVIDER": "fixture", "DEBUG_TRACE": "true",
            "CHROMA_PATH": str(index_dir / "chroma"),
            "MANIFEST_PATH": str(index_dir / "index_manifest.json"),
            "LOCAL_TOKENS_FILE": str(ROOT / "data/identity/local_tokens.json"),
            "FIXTURE_FAULT": "none", "AUTH_MODE": "local_tokens",
        }
        env.update({k.upper(): str(v) for k, v in overrides.items()})
        for k, v in env.items():
            monkeypatch.setenv(k, v)
        from app.config import get_settings
        get_settings.cache_clear()
        from app.main import app
        return TestClient(app)
    yield _make
    from app.config import get_settings
    get_settings.cache_clear()
