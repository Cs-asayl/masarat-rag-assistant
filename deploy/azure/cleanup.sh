#!/usr/bin/env bash
# Delete everything created for this project. Run when the assessment is graded.
set -euo pipefail
cd "$(dirname "$0")"; source ./config.env
read -r -p "Delete resource group $RG and the Entra app registrations for $PREFIX? [y/N] " OK
[ "$OK" = "y" ] || exit 0
for NAME in "${PREFIX}-masarat-api" "${PREFIX}-tester-customer" "${PREFIX}-tester-staff"; do
  ID=$(az ad app list --display-name "$NAME" --query "[0].appId" -o tsv); [ -n "$ID" ] && az ad app delete --id "$ID"
done
az group delete -n "$RG" --yes --no-wait
az keyvault purge -n "$KV" 2>/dev/null || echo "(Key Vault purge runs after RG deletion completes; rerun 'az keyvault purge -n $KV' later if needed)"
echo "Deletion started for $RG."
