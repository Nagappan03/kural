"""Approval queue. Firestore on Google Cloud; in memory when no project is set (free Gemini API key mode).
The owner approves from Gemini Enterprise, the web dashboard, or /api/approvals."""
import os, time, uuid

_mem: dict[str, dict] = {}
_db = None

def _use_firestore() -> bool:
    return os.environ.get("KURAL_APPROVALS", "").lower() != "memory" and bool(os.environ.get("GOOGLE_CLOUD_PROJECT"))

def _client():
    global _db
    if _db is None:
        from google.cloud import firestore
        _db = firestore.Client()
    return _db

def request_approval(action: str, details: str) -> dict:
    """Park an action that needs the owner's approval. Returns the approval id to read back to the user."""
    if _use_firestore():
        from google.cloud import firestore
        ref = _client().collection("approvals").document(uuid.uuid4().hex[:6])  # short id, easy to say
        ref.set({"action": action, "details": details, "status": "pending", "created": firestore.SERVER_TIMESTAMP})
        return {"approval_id": ref.id, "status": "pending"}
    aid = uuid.uuid4().hex[:6]
    _mem[aid] = {"action": action, "details": details, "status": "pending", "created": time.time()}
    return {"approval_id": aid, "status": "pending"}

def list_pending_approvals() -> dict:
    """List actions waiting for the owner's approval."""
    if _use_firestore():
        docs = _client().collection("approvals").where("status", "==", "pending").stream()
        return {"pending": [{"id": d.id, **d.to_dict()} for d in docs]}
    return {"pending": [{"id": k, **v} for k, v in _mem.items() if v["status"] == "pending"]}

def decide(approval_id: str, approve: bool) -> dict:
    """Owner's decision on a parked action (used by the web dashboard)."""
    status = "approved" if approve else "rejected"
    if _use_firestore():
        _client().collection("approvals").document(approval_id).update({"status": status})
    elif approval_id in _mem:
        _mem[approval_id]["status"] = status
    else:
        return {"error": "unknown approval id"}
    return {"approval_id": approval_id, "status": status}

def get_status(approval_id: str) -> str | None:
    """Status of one approval: pending, approved or rejected."""
    if _use_firestore():
        d = _client().collection("approvals").document(approval_id).get()
        return d.to_dict().get("status") if d.exists else None
    return _mem.get(approval_id, {}).get("status")

def check_approval(approval_id: str) -> dict:
    """Check whether the owner has approved or rejected a parked action."""
    return {"approval_id": approval_id, "status": get_status(approval_id) or "unknown"}
