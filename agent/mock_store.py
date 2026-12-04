"""In-memory demo store with the same tool signatures as shopify_tools.
Used when KURAL_STORE=mock or no SHOPIFY_STORE is set, so the demo link works without a Shopify store."""
import itertools, time

STORE_LABEL = "Demo store"

_PRODUCTS = [
    ("Red Cotton Saree", 1499, 12), ("Kanchipuram Silk Saree", 8999, 4), ("Chettinad Cotton Saree", 1899, 9),
    ("Men's White Veshti", 599, 30), ("Kurta Set Blue", 1299, 15), ("Silk Dupatta Green", 799, 20),
    ("Kids Pavadai Set", 999, 10), ("Handloom Towel Pack", 349, 40),
]
_store = {f"gid://mock/InventoryItem/{i+1}": {"title": t, "price": p, "qty": q,
          "variant_id": f"gid://mock/ProductVariant/{i+1}"} for i, (t, p, q) in enumerate(_PRODUCTS)}
_orders: dict[str, dict] = {}
_seq = itertools.count(1001)

def _t(d: dict, t0: float) -> dict:
    d["_latency_ms"] = int((time.time() - t0) * 1000)
    return d

def find_product(name: str) -> dict:
    """Find products and variants matching a spoken product name. Returns ids, titles, prices and stock."""
    t0 = time.time(); words = name.lower().split()
    hits = [{"inventory_item_id": k, "variant_id": v["variant_id"], "title": v["title"], "price_inr": v["price"],
             "available": v["qty"]} for k, v in _store.items() if all(w in v["title"].lower() for w in words)]
    return _t({"matches": hits}, t0)

def adjust_stock(inventory_item_id: str, delta: int) -> dict:
    """Add (positive) or remove (negative) stock for one inventory item. Call only after the user confirmed the read-back."""
    t0 = time.time(); item = _store.get(inventory_item_id)
    if not item:
        return {"error": "unknown inventory item"}
    before = item["qty"]
    if before + delta < 0:
        return {"error": f"only {before} in stock"}
    item["qty"] = before + delta
    return _t({"title": item["title"], "before": before, "after": item["qty"]}, t0)

def create_cod_order(variant_id: str, quantity: int, customer_name: str, phone: str = "") -> dict:
    """Create a cash-on-delivery order. Call only after confirmation."""
    t0 = time.time()
    item = next((v for v in _store.values() if v["variant_id"] == variant_id), None)
    if not item:
        return {"error": "unknown variant"}
    if item["qty"] < quantity:
        return {"error": f"only {item['qty']} in stock"}
    item["qty"] -= quantity
    name = f"#{next(_seq)}"
    _orders[name] = {"name": name, "item": item["title"], "quantity": quantity, "customer": customer_name,
                     "phone": phone, "total_inr": item["price"] * quantity, "financial": "PENDING", "fulfillment": "UNFULFILLED"}
    return _t({"order": _orders[name]}, t0)

def order_status(order_name: str) -> dict:
    """Look up an order by its name, for example #1042."""
    t0 = time.time(); key = order_name if order_name.startswith("#") else f"#{order_name}"
    return _t({"order": _orders.get(key)} if key in _orders else {"error": "no such order"}, t0)

def mark_fulfilled(order_name: str) -> dict:
    """Mark an order as fulfilled (packed and handed to the courier). Call only after confirmation."""
    t0 = time.time(); key = order_name if order_name.startswith("#") else f"#{order_name}"
    o = _orders.get(key)
    if not o:
        return {"error": "no such order"}
    o["fulfillment"] = "FULFILLED"
    return _t({"order": o}, t0)

def refund_order(order_name: str, amount_inr: float, reason: str = "") -> dict:
    """Low-level refund. Use issue_refund instead, which enforces the owner-approval rule."""
    t0 = time.time(); key = order_name if order_name.startswith("#") else f"#{order_name}"
    o = _orders.get(key)
    if not o:
        return {"error": "no such order"}
    if amount_inr > o["total_inr"] - o.get("refunded_inr", 0):
        return {"error": f"order total is only {o['total_inr']} rupees"}
    o["refunded_inr"] = o.get("refunded_inr", 0) + amount_inr
    o["financial"] = "REFUNDED" if o["refunded_inr"] >= o["total_inr"] else "PARTIALLY_REFUNDED"
    return _t({"order": o, "refunded_inr": amount_inr}, t0)

def cancel_order(order_name: str) -> dict:
    """Cancel an order and put its stock back. Used to undo an order."""
    t0 = time.time(); key = order_name if order_name.startswith("#") else f"#{order_name}"
    o = _orders.get(key)
    if not o or o.get("cancelled"):
        return {"error": "no such open order"}
    o["cancelled"] = True
    item = next(v for v in _store.values() if v["title"] == o["item"])
    item["qty"] += o["quantity"]
    return _t({"order": o}, t0)

def demo_order(quantity: int = 1) -> str:
    """Seed one paid order so the refund demo has something to refund."""
    k = next(iter(_store)); v = _store[k]
    name = f"#{next(_seq)}"
    _orders[name] = {"name": name, "item": v["title"], "quantity": quantity, "customer": "Demo customer", "phone": "",
                     "total_inr": v["price"] * quantity, "financial": "PAID", "fulfillment": "FULFILLED"}
    return name

def list_products() -> dict:
    """All products with price and stock, for the dashboard."""
    return {"products": [{"title": v["title"], "price_inr": v["price"], "available": v["qty"]} for v in _store.values()],
            "orders": list(_orders.values())[-5:]}
