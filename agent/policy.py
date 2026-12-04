"""Business rules checked before any write. Keep them simple and explainable in the demo."""
import os

def check_refund(amount_inr: float) -> dict:
    """Return whether a refund can run now or needs the owner's approval."""
    limit = float(os.environ.get("REFUND_APPROVAL_LIMIT_INR", "2000"))
    if amount_inr > limit:
        return {"allowed": False, "needs_approval": True, "reason": f"Refund above the {limit:.0f} rupee limit"}
    return {"allowed": True, "needs_approval": False}

def check_stock_change(delta: int) -> dict:
    """Flag unusually large stock changes, which are often mishearings."""
    if abs(delta) > 50:
        return {"allowed": False, "needs_confirmation": True, "reason": "Large change, confirm the number again"}
    return {"allowed": True}
