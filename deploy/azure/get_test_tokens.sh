#!/usr/bin/env bash
# Fetch short-lived access tokens for the two TEST client identities and write
# tokens.cloud.json (git-ignored) for scripts/run_eval.py and smoke_test.sh.
set -euo pipefail
cd "$(dirname "$0")"; source ./config.env; source ./auth.env
token_for () {
  local CID=$1 ROLE=$2
  local SECRET; SECRET=$(az keyvault secret show --vault-name "$KV" -n "tester-$ROLE-secret" --query value -o tsv)
  curl -s -X POST "https://login.microsoftonline.com/$TENANT_ID/oauth2/v2.0/token" \
    --data-urlencode "client_id=$CID" --data-urlencode "client_secret=$SECRET" \
    --data-urlencode "grant_type=client_credentials" --data-urlencode "scope=api://$API_APP_ID/.default" \
    | jq -r .access_token
}
C=$(token_for "$TESTER_CUSTOMER_CLIENT_ID" customer)
S=$(token_for "$TESTER_STAFF_CLIENT_ID" staff)
jq -n --arg c "$C" --arg s "$S" '{customer:$c, staff:$s}' > ../../tokens.cloud.json
chmod 600 ../../tokens.cloud.json
echo "Wrote tokens.cloud.json (expires in ~60 min, git-ignored)."
