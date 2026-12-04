"""Rules enforced in code, not only in the prompt: owner approval for big refunds, and undo of the last write.
The judges asked to keep owner approval enforced for large refunds, so the refund tool itself checks it."""
from . import policy, approvals

class Guard:
    def __init__(self, store):
        self.st = store
        self.last = None  # (kind, data) of the last write, for undo

    def adjust_stock(self, inventory_item_id: str, delta: int) -> dict:
        """Add (positive) or remove (negative) stock for one item. Call only after the user said yes to the read-back."""
        chk = policy.check_stock_change(delta)
        if not chk["allowed"]:
            return chk
        r = self.st.adjust_stock(inventory_item_id, delta)
        if "error" not in r and not r.get("errors"):
            self.last = ("stock", {"inventory_item_id": inventory_item_id, "delta": delta})
        return r

    def create_cod_order(self, variant_id: str, quantity: int, customer_name: str, phone: str = "") -> dict:
        """Create a cash-on-delivery order. Call only after the user said yes to the read-back."""
        r = self.st.create_cod_order(variant_id, quantity, customer_name, phone)
        name = (r.get("order") or {}).get("name")
        if name:
            self.last = ("order", {"order_name": name})
        return r

    def issue_refund(self, order_name: str, amount_inr: float, reason: str = "", approval_id: str = "") -> dict:
        """Refund an order. Refunds above the limit need an approval_id that the owner has approved.
        If this returns needs_approval, tell the user it is waiting for the owner."""
        chk = policy.check_refund(amount_inr)
        if chk["needs_approval"]:
            status = approvals.get_status(approval_id) if approval_id else None
            if status != "approved":
                if not approval_id:
                    a = approvals.request_approval("refund", f"{order_name}: {amount_inr:.0f} rupees. {reason}".strip())
                    return {"needs_approval": True, "approval_id": a["approval_id"], "reason": chk["reason"]}
                return {"needs_approval": True, "approval_id": approval_id, "status": status or "unknown"}
        return self.st.refund_order(order_name, amount_inr, reason)

    def undo_last(self) -> dict:
        """Undo the last stock change or order. Read back what will be undone and wait for a yes first."""
        if not self.last:
            return {"error": "nothing to undo"}
        kind, d = self.last
        r = (self.st.adjust_stock(d["inventory_item_id"], -d["delta"]) if kind == "stock"
             else self.st.cancel_order(d["order_name"]))
        if "error" not in r:
            self.last = None
        return {"undone": kind, **r}
