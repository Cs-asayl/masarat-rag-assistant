#!/usr/bin/env bash
# Store the model API key in Key Vault. The key is read from a hidden prompt:
# it never appears in shell history, files, the image or logs.
set -euo pipefail
cd "$(dirname "$0")"; source ./config.env

read -r -s -p "Paste LLM API key (input hidden): " LLM_API_KEY; echo
[ -n "$LLM_API_KEY" ] || { echo "Empty key - aborting"; exit 1; }
az keyvault secret set --vault-name "$KV" -n llm-api-key --value "$LLM_API_KEY" -o none
unset LLM_API_KEY
echo "Secret 'llm-api-key' stored in $KV (value not shown)."
