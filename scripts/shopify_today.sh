#!/usr/bin/env bash
# Connects to the Shopify dev store and loads the demo catalogue. Works in Cloud Shell before any billing is set up.
# Usage (from the kural folder): bash scripts/shopify_today.sh
# Nothing typed here is saved to disk; the secret is not shown on screen.
set -euo pipefail
read -rp "Dev store address (like kural-demo.myshopify.com): " SHOPIFY_STORE
read -rp "Kural app Client ID: " SHOPIFY_CLIENT_ID
read -rsp "Kural app Client secret: " SHOPIFY_CLIENT_SECRET; echo
export SHOPIFY_STORE SHOPIFY_CLIENT_ID SHOPIFY_CLIENT_SECRET SHOPIFY_API_VERSION=2026-10
python3 -m pip install --quiet --user requests >/dev/null
python3 -m scripts.check_shopify
python3 -m scripts.seed_store
echo "Done. Note the Location id printed above; never share the secret."
