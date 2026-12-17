# syntax=docker/dockerfile:1
# Masarat Policy Assistant - production image
# Contents: service code + pinned dependencies + pinned encoder + approved Chroma index.
# Secrets are NOT in this image. They are supplied at runtime.

FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# >>> SOLUTION M9: create a non-root user 'app' (uid 10001) with home /home/app,
# >>> SOLUTION M9: set WORKDIR /app and install requirements.txt BEFORE copying code (layer caching).
RUN useradd --create-home --uid 10001 app
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
# <<< SOLUTION

COPY app/ app/
COPY scripts/ scripts/
COPY data/raw/ data/raw/
# NOTE: data/identity (local token fixture) is deliberately NOT copied into the image.
# For local container tests it is mounted read-only at runtime; cloud uses AUTH_MODE=easyauth.

# Build the approved index INSIDE the image with the pinned encoder.
# The encoder model is downloaded once here and cached in the image.
ARG EMBEDDING_BACKEND=minilm
ENV EMBEDDING_BACKEND=${EMBEDDING_BACKEND} \
    CHROMA_PATH=/app/artifacts/chroma \
    MANIFEST_PATH=/app/artifacts/index_manifest.json
# >>> SOLUTION M9: give 'app' ownership of /app, switch USER to app, then run
# >>> SOLUTION M9: python -m scripts.ingest --out /app/artifacts --backend ${EMBEDDING_BACKEND}
RUN chown -R app:app /app
USER app
RUN python -m scripts.ingest --raw data/raw --out /app/artifacts --backend ${EMBEDDING_BACKEND}
# <<< SOLUTION

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health/live',timeout=3).status==200 else 1)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
