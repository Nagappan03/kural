"""Shopify Admin GraphQL tools for Kural (API 2026-10)."""
import os, time, uuid, requests
from .shopify_auth import get_token, shop_domain

API_VERSION = os.environ.get("SHOPIFY_API_VERSION", "2026-10")
STORE_LABEL = os.environ.get("SHOPIFY_STORE", "Shopify")
_location = {"id": os.environ.get("SHOPIFY_LOCATION_ID") or None}

def _gql(query: str, variables: dict | None = None) -> dict:
    url = f"https://{shop_domain()}/admin/api/{API_VERSION}/graphql.json"
    t0 = time.time()
    r = requests.post(url, json={"query": query, "variables": variables or {}},
                      headers={"X-Shopify-Access-Token": get_token()}, timeout=20)
    r.raise_for_status()
    data = r.json()
    data["_latency_ms"] = int((time.time() - t0) * 1000)
    return data

def location_id() -> str:
    """The store's first active location, unless SHOPIFY_LOCATION_ID is set."""
    if not _location["id"]:
        d = _gql("{ locations(first:5, query:\"active:true\"){ nodes{ id name } } }")
        _location["id"] = d["data"]["locations"]["nodes"][0]["id"]
    return _location["id"]

def find_product(name: str) -> dict:
    """Find products and variants matching a spoken product name. Returns ids, titles, prices and stock."""
    q = """query($q:String!){ products(first:5, query:$q){ nodes{ id title
          variants(first:5){ nodes{ id title price inventoryQuantity inventoryItem{ id } } } } } }"""
    return _gql(q, {"q": f"title:*{name}*"})

def _available(inventory_item_id: str) -> int | None:
    q = """query($id:ID!,$loc:ID!){ inventoryItem(id:$id){ inventoryLevel(locationId:$loc){
          quantities(names:["available"]){ name quantity } } } }"""
    d = _gql(q, {"id": inventory_item_id, "loc": location_id()})
    lvl = ((d.get("data") or {}).get("inventoryItem") or {}).get("inventoryLevel")
    return lvl["quantities"][0]["quantity"] if lvl else None

def adjust_stock(inventory_item_id: str, delta: int) -> dict:
    """Add (positive) or remove (negative) stock for one inventory item. Call only after the user confirmed the read-back."""
    before = _available(inventory_item_id)
    q = """mutation($input:InventoryAdjustQuantitiesInput!,$key:String!){
          inventoryAdjustQuantities(input:$input) @idempotent(key:$key){
            inventoryAdjustmentGroup{ reason changes{ name delta quantityAfterChange } }
            userErrors{ field message } } }"""
    change = {"delta": delta, "inventoryItemId": inventory_item_id, "locationId": location_id(),
              "changeFromQuantity": before}
    d = _gql(q, {"key": str(uuid.uuid4()), "input": {"reason": "correction", "name": "available",
             "referenceDocumentUri": "kural://voice-adjustment", "changes": [change]}})
    d["_before"] = before
    return d

def create_cod_order(variant_id: str, quantity: int, customer_name: str, phone: str = "") -> dict:
    """Create a cash-on-delivery order: a draft order completed with payment pending. Call only after confirmation."""
    q = """mutation($input:DraftOrderInput!){ draftOrderCreate(input:$input){ draftOrder{ id name } userErrors{ field message } } }"""
    d = _gql(q, {"input": {"lineItems": [{"variantId": variant_id, "quantity": quantity}],
        "note": f"COD via Kural for {customer_name} {phone}".strip(), "tags": ["kural", "cod"]}})
    draft = (d.get("data") or {}).get("draftOrderCreate", {}).get("draftOrder")
    if not draft:
        return d
    # paymentPending is deprecated but still accepted in 2026-10; it keeps COD orders unpaid.
    c = """mutation($id:ID!){ draftOrderComplete(id:$id, paymentPending:true){ draftOrder{ order{ id name } } userErrors{ field message } } }"""
    return _gql(c, {"id": draft["id"]})

def order_status(order_name: str) -> dict:
    """Look up an order by its name, for example #1042."""
    q = """query($q:String!){ orders(first:1, query:$q){ nodes{ id name displayFinancialStatus displayFulfillmentStatus
          totalPriceSet{ shopMoney{ amount currencyCode } } } } }"""
    return _gql(q, {"q": f"name:{order_name}"})

def mark_fulfilled(order_name: str) -> dict:
    """Mark an order as fulfilled. Call only after confirmation."""
    o = order_status(order_name)
    node = ((o.get("data") or {}).get("orders") or {}).get("nodes") or []
    if not node:
        return {"error": "no such order"}
    q = """query($id:ID!){ order(id:$id){ fulfillmentOrders(first:5){ nodes{ id status } } } }"""
    fos = [n["id"] for n in _gql(q, {"id": node[0]["id"]})["data"]["order"]["fulfillmentOrders"]["nodes"]
           if n["status"] in ("OPEN", "IN_PROGRESS")]
    if not fos:
        return {"error": "nothing left to fulfil"}
    m = """mutation($f:FulfillmentInput!){ fulfillmentCreate(fulfillment:$f){ fulfillment{ id status } userErrors{ field message } } }"""
    return _gql(m, {"f": {"lineItemsByFulfillmentOrder": [{"fulfillmentOrderId": i} for i in fos], "notifyCustomer": False}})

def refund_order(order_name: str, amount_inr: float, reason: str = "") -> dict:
    """Refunds on the real store are not wired yet (COD orders have no captured payment to refund)."""
    return {"error": "refunds run on the demo store in this prototype"}

def cancel_order(order_name: str) -> dict:
    """Cancelling on the real store is not wired yet."""
    return {"error": "order undo runs on the demo store in this prototype"}

def list_products() -> dict:
    """All products with price and stock, for the dashboard."""
    d = _gql("""{ products(first:20, sortKey:TITLE){ nodes{ title variants(first:1){ nodes{ price inventoryQuantity } } } }
                 orders(first:5, reverse:true){ nodes{ name displayFinancialStatus displayFulfillmentStatus } } }""")
    data = d.get("data") or {}
    prods = [{"title": p["title"], "price_inr": float(p["variants"]["nodes"][0]["price"]),
              "available": p["variants"]["nodes"][0]["inventoryQuantity"]} for p in data.get("products", {}).get("nodes", [])
             if p["variants"]["nodes"]]
    orders = [{"name": o["name"], "financial": o["displayFinancialStatus"], "fulfillment": o["displayFulfillmentStatus"]}
              for o in data.get("orders", {}).get("nodes", [])]
    return {"products": prods, "orders": orders}
