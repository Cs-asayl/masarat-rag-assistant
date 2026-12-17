#!/usr/bin/env bash
# Post-deployment smoke checks: health, unauthenticated 401, grounded answer, no-answer, access boundary.
set -euo pipefail
cd "$(dirname "$0")"
URL=${1:-$(cat ./last_url.txt)}
TOK=../../tokens.cloud.json
CUST=$(jq -r .customer $TOK); STAFF=$(jq -r .staff $TOK)
pass=0; fail=0
check () { if [ "$2" = "$3" ]; then echo "PASS  $1"; pass=$((pass+1)); else echo "FAIL  $1 (expected $3, got $2)"; fail=$((fail+1)); fi; }
ask () { curl -s -o /tmp/resp.json -w "%{http_code}" -X POST "$URL/ask" -H "Content-Type: application/json" \
          -H "X-Request-ID: smoke-$1" ${2:+-H "Authorization: Bearer $2"} -d "{\"question\":\"$3\"}"; }

check "health (with token)" "$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $CUST" "$URL/health")" 200
check "unauthenticated is rejected" "$(ask noauth '' 'What are the branch hours?')" 401
check "customer grounded answer status" "$(ask transfer "$CUST" 'What is the cutoff time for sending an international transfer?')" 200
check "customer grounded answer cites PUB-003" "$(jq -r '.citations[0].document_id' /tmp/resp.json)" PUB-003
check "no-answer path" "$(ask nofee "$CUST" 'What is the annual fee for a safety deposit box?' >/dev/null; jq -r .outcome /tmp/resp.json)" insufficient_evidence
check "customer cannot use staff note" "$(ask cust-stf "$CUST" 'How much in fees can frontline staff reverse for one customer?' >/dev/null; jq -r '[.citations[].document_id|startswith("STF")]|any' /tmp/resp.json)" false
check "staff can use staff note" "$(ask staff-stf "$STAFF" 'How much in fees can frontline staff reverse for one customer?' >/dev/null; jq -r '.citations[0].document_id' /tmp/resp.json)" STF-001
echo "Smoke: $pass passed, $fail failed"
[ "$fail" -eq 0 ]
