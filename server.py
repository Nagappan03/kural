"""Kural voice gateway: browser <-> WebSocket <-> ADK live session (Gemini Live API).

Browser sends 16 kHz 16-bit mono PCM as binary frames, and JSON text frames for control.
Server sends 24 kHz PCM audio as binary frames, and JSON events (transcripts, tool calls, latency).
"""
import asyncio, base64, json, os, time
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from google.adk.agents import LiveRequestQueue
from google.adk.agents.run_config import RunConfig, StreamingMode
from google.adk.runners import InMemoryRunner
from google.genai import types
from agent.agent import root_agent
from agent import approvals

APP = "kural"
VERSION = "v4 (Dec 4)"
runner = InMemoryRunner(agent=root_agent, app_name=APP)
app = FastAPI()

@app.middleware("http")
async def no_cache(request, call_next):
    """Always serve the latest page after a redeploy (no stale browser cache)."""
    resp = await call_next(request)
    if request.url.path == "/" or request.url.path.endswith((".html", ".js", ".css")):
        resp.headers["Cache-Control"] = "no-store"
    return resp

def run_config() -> RunConfig:
    return RunConfig(
        streaming_mode=StreamingMode.BIDI,
        response_modalities=["AUDIO"],
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
    )

@app.websocket("/ws/{user_id}")
async def ws(websocket: WebSocket, user_id: str):
    await websocket.accept()
    session = await runner.session_service.create_session(app_name=APP, user_id=user_id)
    queue = LiveRequestQueue()
    pending_calls: dict[str, float] = {}

    async def downstream():
        async for event in runner.run_live(user_id=user_id, session_id=session.id,
                                           live_request_queue=queue, run_config=run_config()):
            # Transcripts stream as partial chunks, then one full text. The client merges them into one bubble per turn.
            for kind, tr in (("user_text", event.input_transcription), ("agent_text", event.output_transcription)):
                if tr and tr.text:
                    await websocket.send_text(json.dumps({"type": kind, "text": tr.text, "partial": bool(event.partial),
                                                          "finished": bool(getattr(tr, "finished", False)),
                                                          "lang": getattr(tr, "language_code", None)}))
            if event.interrupted:
                await websocket.send_text(json.dumps({"type": "interrupted"}))
            if event.content and event.content.parts:
                for part in event.content.parts:
                    if part.inline_data and (part.inline_data.mime_type or "").startswith("audio/pcm"):
                        await websocket.send_bytes(part.inline_data.data)
                    if part.function_call:
                        pending_calls[part.function_call.id or part.function_call.name] = time.time()
                        await websocket.send_text(json.dumps({"type": "tool_call", "name": part.function_call.name,
                                                              "args": dict(part.function_call.args or {})}))
                    if part.function_response:
                        key = part.function_response.id or part.function_response.name
                        started = pending_calls.pop(key, None)
                        ms = int((time.time() - started) * 1000) if started else None
                        await websocket.send_text(json.dumps({"type": "tool_result", "name": part.function_response.name,
                                                              "ms": ms, "result": json.dumps(part.function_response.response, default=str)[:2000]}))
            if event.turn_complete:
                await websocket.send_text(json.dumps({"type": "turn_complete"}))

    async def upstream():
        while True:
            msg = await websocket.receive()
            if msg.get("bytes"):
                queue.send_realtime(types.Blob(mime_type="audio/pcm;rate=16000", data=msg["bytes"]))
            elif msg.get("text"):
                data = json.loads(msg["text"])
                if data.get("type") == "text":  # typed fallback, useful for testing without a mic
                    queue.send_content(types.Content(role="user", parts=[types.Part(text=data["text"])]))
            elif msg.get("type") == "websocket.disconnect":
                break

    down = asyncio.create_task(downstream())
    try:
        await upstream()
    except WebSocketDisconnect:
        pass
    finally:
        queue.close()
        down.cancel()

@app.get("/api/approvals")
def pending():
    return approvals.list_pending_approvals()

@app.post("/api/approvals/{approval_id}/{decision}")
def decide(approval_id: str, decision: str):
    return approvals.decide(approval_id, decision == "approve")

@app.get("/api/store")
def store():
    """Current catalogue and stock, for the live inventory panel."""
    from agent.agent import st
    return st.list_products()

@app.get("/api/health")
@app.get("/healthz")
def healthz():
    from agent.agent import st
    return {"ok": True, "version": VERSION, "model": root_agent.model, "store": getattr(st, "STORE_LABEL", "Shopify")}

app.mount("/", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "web"), html=True), name="web")
