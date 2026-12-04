#!/usr/bin/env bash
# Deploy Kural to Cloud Run from Cloud Shell, in the kural folder.
# Usage: PROJECT_ID=kural-gemini bash deploy.sh                       (built-in demo store)
#        PROJECT_ID=kural-gemini SHOPIFY_STORE=kural-demo.myshopify.com bash deploy.sh   (real dev store)
set -euo pipefail
: "${PROJECT_ID:?set PROJECT_ID}"; REGION="${REGION:-us-central1}"
MODEL="${KURAL_LIVE_MODEL:-gemini-3.8-live}"; LIVE_LOCATION="${LIVE_LOCATION:-$REGION}"
ENV="GOOGLE_GENAI_USE_VERTEXAI=TRUE,GOOGLE_CLOUD_PROJECT=$PROJECT_ID,GOOGLE_CLOUD_LOCATION=$LIVE_LOCATION,KURAL_LIVE_MODEL=$MODEL,REFUND_APPROVAL_LIMIT_INR=2000"
SECRETS=()
if [ -n "${SHOPIFY_STORE:-}" ]; then
  ENV="$ENV,SHOPIFY_STORE=$SHOPIFY_STORE,SHOPIFY_API_VERSION=2026-10"
  SECRETS=(--set-secrets "SHOPIFY_CLIENT_ID=shopify-client-id:latest,SHOPIFY_CLIENT_SECRET=shopify-client-secret:latest")
fi
# One instance with session affinity: the demo store and live sessions are in memory.
gcloud run deploy kural --source . --project "$PROJECT_ID" --region "$REGION" --allow-unauthenticated \
  --timeout=3600 --max-instances=1 --session-affinity --memory=1Gi \
  --set-env-vars "$ENV" "${SECRETS[@]}"
echo "Open the URL above, press Start talking, and allow the microphone."
