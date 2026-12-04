# Kural: a voice back office for Shopify merchants

Kural lets a shop owner run their Shopify store's back office by speaking in Tamil, Hindi, English or a mix of them. Built for the Build with Google Gemini hackathon (Hack2skill), Problem Statement 2: Voice-Driven Agentic Workflow Automation.

A merchant says "Red cotton saree stock-la moonu add pannunga". Kural finds the product, reads the plan back in the same language, waits for a yes, writes the change and confirms by voice.

- **Live demo:** https://kural-733802367200.us-central1.run.app/

## What it does
- Stock updates, cash-on-delivery orders, fulfilment, refunds, order lookup and undo, all by voice.
- Understands code-mixed speech (Tanglish, Hinglish) and corrections mid-sentence ("anju... illa, moonu mattum"), with barge-in.
- Reads back every write and waits for confirmation; never guesses a number it didn't hear.
- Refunds over Rs 2,000 are blocked in code (`agent/guard.py`) until the owner approves them on the dashboard.
- The web app shows the conversation, every backend call with its latency, live stock, pending approvals and time per task against the Shopify admin.

## How it's built
- **Voice model:** Gemini Live API on Vertex AI (`KURAL_LIVE_MODEL`, default `gemini-3.8-live`).
- **Agent:** Google Agent Development Kit (ADK) in Python, bidirectional streaming (`agent/agent.py`).
- **Gateway:** FastAPI WebSocket server on Cloud Run (`server.py`); the browser streams 16 kHz PCM up and plays 24 kHz audio back (`web/`).
- **State:** Firestore for owner approvals; Secret Manager for Shopify credentials.
- **Commerce:** Shopify Admin GraphQL API 2026-10 with Dev Dashboard client credentials (`agent/shopify_tools.py`), or a built-in demo store (`agent/mock_store.py`) when no store is set.

## Layout
- `agent/` the ADK agent, tools, approval guard, Shopify client and demo store
- `web/` the browser client (HTML, CSS, JavaScript with the Web Audio API)
- `scripts/` Shopify connection check and demo catalogue seeding
- `server.py` the WebSocket voice gateway and dashboard API
- `setup_cloud.sh`, `deploy.sh` one-time Google Cloud setup and Cloud Run deploy

## Run it
On Google Cloud (Cloud Shell):
```
PROJECT_ID=your-project bash setup_cloud.sh
PROJECT_ID=your-project bash deploy.sh
```
`setup_cloud.sh` asks for a Shopify app client ID and secret and keeps them in Secret Manager; press Enter to skip and use the built-in demo store. To use a real Shopify dev store, also run `deploy.sh` with `SHOPIFY_STORE=your-store.myshopify.com`.

Locally: copy `agent/env.example` to `agent/.env`, fill it in, then
```
pip install -r agent/requirements.txt
uvicorn server:app --port 8080
```

Never commit API keys, Shopify secrets or `.env` files.
