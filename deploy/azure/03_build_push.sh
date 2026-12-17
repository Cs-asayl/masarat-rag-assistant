#!/usr/bin/env bash
# Build the image for linux/amd64 (required on Apple Silicon), push to ACR, record the digest.
set -euo pipefail
cd "$(dirname "$0")"; source ./config.env
ROOT="$(cd ../.. && pwd)"
REF="$ACR.azurecr.io/$IMAGE_REPO:$IMAGE_TAG"

az acr login -n "$ACR"
docker buildx build --platform linux/amd64 -t "$REF" --push "$ROOT"

DIGEST=$(az acr repository show -n "$ACR" --image "$IMAGE_REPO:$IMAGE_TAG" --query digest -o tsv)
echo "$DIGEST" > ./last_digest.txt
echo "Pushed $REF"
echo "Digest: $DIGEST  (saved to deploy/azure/last_digest.txt - deploy by digest, not tag)"
