#!/usr/bin/env bash
# Put Microsoft Entra ID authentication (Easy Auth) in front of the app.
# - API app registration with app roles 'customer' and 'staff'
# - Two TEST client apps (tester-customer, tester-staff) with those roles, for automated smoke tests
# - Unauthenticated requests are rejected with 401 before they reach the API.
set -euo pipefail
cd "$(dirname "$0")"; source ./config.env
TENANT=$(az account show --query tenantId -o tsv)

cat > ./roles.json <<'JSON'
[
 {"allowedMemberTypes":["User","Application"],"description":"Bank customer","displayName":"customer",
  "isEnabled":true,"value":"customer","id":"6a1a5e0c-1b8e-4c51-9a1f-1a2b3c4d5e61"},
 {"allowedMemberTypes":["User","Application"],"description":"Bank staff","displayName":"staff",
  "isEnabled":true,"value":"staff","id":"6a1a5e0c-1b8e-4c51-9a1f-1a2b3c4d5e62"}
]
JSON

API_APP_ID=$(az ad app create --display-name "${PREFIX}-masarat-api" --app-roles @roles.json \
  --sign-in-audience AzureADMyOrg --query appId -o tsv)
az ad app update --id "$API_APP_ID" --identifier-uris "api://$API_APP_ID"
az ad app update --id "$API_APP_ID" --set api.requestedAccessTokenVersion=2
az ad sp create --id "$API_APP_ID" -o none || true
API_SP=$(az ad sp show --id "$API_APP_ID" --query id -o tsv)
AUTH_SECRET=$(az ad app credential reset --id "$API_APP_ID" --display-name easyauth --years 1 --query password -o tsv)

az containerapp auth microsoft update -g "$RG" -n "$APP" \
  --client-id "$API_APP_ID" --client-secret "$AUTH_SECRET" \
  --issuer "https://login.microsoftonline.com/$TENANT/v2.0" \
  --allowed-audiences "api://$API_APP_ID" "$API_APP_ID" --yes -o none
unset AUTH_SECRET
az containerapp auth update -g "$RG" -n "$APP" --enabled true \
  --unauthenticated-client-action Return401 -o none

echo "API_APP_ID=$API_APP_ID" > ./auth.env
echo "TENANT_ID=$TENANT" >> ./auth.env

# Test client identities (for smoke tests and the eval runner only)
for ROLE in customer staff; do
  CID=$(az ad app create --display-name "${PREFIX}-tester-$ROLE" --query appId -o tsv)
  az ad sp create --id "$CID" -o none || true
  SP=$(az ad sp show --id "$CID" --query id -o tsv)
  ROLE_ID=$(jq -r ".[] | select(.value==\"$ROLE\") | .id" roles.json)
  az rest --method POST --uri "https://graph.microsoft.com/v1.0/servicePrincipals/$SP/appRoleAssignments" \
    --body "{\"principalId\":\"$SP\",\"resourceId\":\"$API_SP\",\"appRoleId\":\"$ROLE_ID\"}" -o none
  SECRET=$(az ad app credential reset --id "$CID" --display-name tester --years 1 --query password -o tsv)
  az keyvault secret set --vault-name "$KV" -n "tester-$ROLE-secret" --value "$SECRET" -o none
  unset SECRET
  UPPER=$(echo "$ROLE" | tr "[:lower:]" "[:upper:]")
  echo "TESTER_${UPPER}_CLIENT_ID=$CID" >> ./auth.env
done
echo "Easy Auth enabled. IDs (not secrets) written to deploy/azure/auth.env"
