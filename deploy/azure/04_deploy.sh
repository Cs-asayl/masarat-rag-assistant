#!/usr/bin/env bash
# Create/update the Container Apps environment and app from a YAML spec.
# The image is referenced by DIGEST. The API key is a Key Vault reference.
set -euo pipefail
cd "$(dirname "$0")"; source ./config.env
DIGEST=$(cat ./last_digest.txt)

LAW_ID=$(az monitor log-analytics workspace show -g "$RG" -n "$LAW" --query customerId -o tsv)
LAW_KEY=$(az monitor log-analytics workspace get-shared-keys -g "$RG" -n "$LAW" --query primarySharedKey -o tsv)
if ! az containerapp env show -g "$RG" -n "$ACA_ENV" -o none 2>/dev/null; then
  az containerapp env create -g "$RG" -n "$ACA_ENV" -l "$LOCATION" \
    --logs-workspace-id "$LAW_ID" --logs-workspace-key "$LAW_KEY" -o none
fi
unset LAW_KEY

ENV_ID=$(az containerapp env show -g "$RG" -n "$ACA_ENV" --query id -o tsv)
UAMI_ID=$(az identity show -g "$RG" -n "$UAMI" --query id -o tsv)
KV_URI=$(az keyvault show -n "$KV" --query properties.vaultUri -o tsv)

cat > ./app.rendered.yaml <<YAML
location: ${LOCATION}
identity:
  type: UserAssigned
  userAssignedIdentities:
    ${UAMI_ID}: {}
properties:
  managedEnvironmentId: ${ENV_ID}
  configuration:
    activeRevisionsMode: Single
    ingress:
      external: true
      targetPort: 8000
      transport: auto
      allowInsecure: false
    registries:
      - server: ${ACR}.azurecr.io
        identity: ${UAMI_ID}
    secrets:
      - name: llm-api-key
        keyVaultUrl: ${KV_URI}secrets/llm-api-key
        identity: ${UAMI_ID}
  template:
    containers:
      - name: api
        image: ${ACR}.azurecr.io/${IMAGE_REPO}@${DIGEST}
        resources:
          cpu: 1.0
          memory: 2Gi
        env:
          - { name: APP_ENV, value: prod }
          - { name: SERVICE_STAGE, value: rag_v1 }
          - { name: DEBUG_TRACE, value: "false" }
          - { name: AUTH_MODE, value: easyauth }
          - { name: LLM_PROVIDER, value: ${LLM_PROVIDER} }
          - { name: MODEL_ROUTE, value: ${MODEL_ROUTE} }
          - { name: AZURE_OPENAI_ENDPOINT, value: ${AZURE_OPENAI_ENDPOINT} }
          - { name: AZURE_OPENAI_API_VERSION, value: "${AZURE_OPENAI_API_VERSION}" }
          - { name: LLM_API_KEY, secretRef: llm-api-key }
          - { name: EMBEDDING_BACKEND, value: minilm }
          - { name: CONTEXT_BUDGET_WORDS, value: "250" }
        probes:
          - type: Startup
            httpGet: { path: /health/live, port: 8000 }
            initialDelaySeconds: 5
            periodSeconds: 5
            failureThreshold: 24
          - type: Readiness
            httpGet: { path: /health/ready, port: 8000 }
            periodSeconds: 10
            failureThreshold: 3
          - type: Liveness
            httpGet: { path: /health/live, port: 8000 }
            periodSeconds: 30
            failureThreshold: 3
    scale:
      minReplicas: 1
      maxReplicas: 2
YAML

if az containerapp show -g "$RG" -n "$APP" -o none 2>/dev/null; then
  az containerapp update -g "$RG" -n "$APP" --yaml ./app.rendered.yaml -o none
else
  az containerapp create -g "$RG" -n "$APP" --yaml ./app.rendered.yaml -o none
fi

FQDN=$(az containerapp show -g "$RG" -n "$APP" --query properties.configuration.ingress.fqdn -o tsv)
REV=$(az containerapp show -g "$RG" -n "$APP" --query properties.latestRevisionName -o tsv)
echo "https://$FQDN" > ./last_url.txt
printf "URL: https://%s\nRevision: %s\nDigest: %s\n" "$FQDN" "$REV" "$DIGEST" | tee ./release_record.txt
az containerapp revision show -g "$RG" -n "$APP" --revision "$REV" \
  --query "{revision:name, health:properties.healthState, running:properties.runningState}" -o table
