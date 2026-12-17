#!/usr/bin/env bash
# Provision shared infrastructure: RG, Log Analytics, ACR, Key Vault, managed identity, role assignments.
set -euo pipefail
cd "$(dirname "$0")"; source ./config.env

az group create -n "$RG" -l "$LOCATION" -o none
echo "Resource group: $RG"

az monitor log-analytics workspace create -g "$RG" -n "$LAW" -l "$LOCATION" -o none
az acr create -g "$RG" -n "$ACR" --sku Basic --admin-enabled false -o none
az keyvault create -g "$RG" -n "$KV" -l "$LOCATION" --enable-rbac-authorization true -o none
az identity create -g "$RG" -n "$UAMI" -o none

UAMI_PRINCIPAL=$(az identity show -g "$RG" -n "$UAMI" --query principalId -o tsv)
ACR_ID=$(az acr show -n "$ACR" --query id -o tsv)
KV_ID=$(az keyvault show -n "$KV" --query id -o tsv)
ME=$(az ad signed-in-user show --query id -o tsv)

# Least privilege: the app identity can PULL images and READ secrets. Nothing else.
az role assignment create --assignee-object-id "$UAMI_PRINCIPAL" --assignee-principal-type ServicePrincipal \
  --role AcrPull --scope "$ACR_ID" -o none
az role assignment create --assignee-object-id "$UAMI_PRINCIPAL" --assignee-principal-type ServicePrincipal \
  --role "Key Vault Secrets User" --scope "$KV_ID" -o none
# You (the operator) may write secrets into the vault.
az role assignment create --assignee-object-id "$ME" --assignee-principal-type User \
  --role "Key Vault Secrets Officer" --scope "$KV_ID" -o none

echo "Provisioned. Role assignments can take 1-5 minutes to propagate."
