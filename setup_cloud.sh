#!/usr/bin/env bash
# Run in Google Cloud Shell from the kural folder.
# Usage: PROJECT_ID=your-project REGION=us-central1 bash setup_cloud.sh
set -euo pipefail
: "${PROJECT_ID:?set PROJECT_ID}"; REGION="${REGION:-us-central1}"
gcloud config set project "$PROJECT_ID"
gcloud services enable aiplatform.googleapis.com run.googleapis.com firestore.googleapis.com \
  bigquery.googleapis.com secretmanager.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com
gcloud firestore databases create --location="$REGION" --type=firestore-native || true
# Shopify app's client ID and secret (optional: press Enter to skip and use the built-in demo store).
read -rp "Shopify app Client ID (Enter to skip): " CID
if [ -n "$CID" ]; then
  read -rsp "Shopify app Client secret: " CSEC; echo
  for pair in "shopify-client-id:$CID" "shopify-client-secret:$CSEC"; do
    name="${pair%%:*}"; val="${pair#*:}"
    if gcloud secrets describe "$name" >/dev/null 2>&1; then printf '%s' "$val" | gcloud secrets versions add "$name" --data-file=-
    else printf '%s' "$val" | gcloud secrets create "$name" --data-file=-; fi
  done
fi
PN=$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')
gcloud projects add-iam-policy-binding "$PROJECT_ID" --member="serviceAccount:${PN}-compute@developer.gserviceaccount.com" --role=roles/aiplatform.user >/dev/null
gcloud projects add-iam-policy-binding "$PROJECT_ID" --member="serviceAccount:${PN}-compute@developer.gserviceaccount.com" --role=roles/datastore.user >/dev/null
# Cloud Run source deploys build with the compute service account on new projects.
gcloud projects add-iam-policy-binding "$PROJECT_ID" --member="serviceAccount:${PN}-compute@developer.gserviceaccount.com" --role=roles/cloudbuild.builds.builder >/dev/null
for S in shopify-client-id shopify-client-secret; do
  gcloud secrets describe "$S" >/dev/null 2>&1 || continue
  gcloud secrets add-iam-policy-binding "$S" --member="serviceAccount:${PN}-compute@developer.gserviceaccount.com" --role=roles/secretmanager.secretAccessor >/dev/null
done
echo "Setup done. Deploy with: bash deploy.sh"
