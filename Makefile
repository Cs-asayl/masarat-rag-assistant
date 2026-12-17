# Common tasks. Run `make help`.
.PHONY: help install test index index-offline verify run eval eval-fault docker-build docker-run docker-smoke
IMAGE ?= masarat-rag:local
help:          ## Show targets
	@grep -E "^[a-z-]+:.*##" Makefile | sed "s/:.*##/ -/"
install:       ## Install dependencies
	pip install -r requirements-dev.txt
test:          ## Run unit + API tests (offline, no API key)
	pytest -q
index:         ## Build Chroma index with the pinned MiniLM encoder
	python -m scripts.ingest --backend minilm
index-offline: ## Build index with the offline hash encoder (no download)
	python -m scripts.ingest --backend hash
verify:        ## Verify index assets against manifest
	python -m scripts.verify_assets
run:           ## Run API locally (reads .env)
	uvicorn app.main:app --reload --port 8000
eval:          ## Run evaluation suite against local API
	python -m scripts.run_eval --base-url http://localhost:8000
eval-fault:    ## Run fault case (server must run with FIXTURE_FAULT=timeout)
	python -m scripts.run_eval --base-url http://localhost:8000 --fault-mode
docker-build:  ## Build the image (linux/amd64 for Azure)
	docker buildx build --platform linux/amd64 -t $(IMAGE) --load .
docker-run:    ## Run the image locally with runtime settings from .env
	docker run --rm --name masarat -p 8000:8000 --env-file .env -e CHROMA_PATH=/app/artifacts/chroma -e MANIFEST_PATH=/app/artifacts/index_manifest.json -e EMBEDDING_BACKEND=minilm -v $(PWD)/data/identity:/app/data/identity:ro $(IMAGE)
docker-smoke:  ## Smoke test the running container
	curl -s localhost:8000/health && echo && python -m scripts.run_eval --base-url http://localhost:8000
