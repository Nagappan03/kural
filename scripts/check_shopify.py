"""Checks the Shopify dev store connection. Run: python -m scripts.check_shopify (from the kural folder, with env vars set).
Prints the shop name, granted scopes and the location id. Never prints the token."""
from agent.shopify_auth import granted_scopes
from agent.shopify_tools import _gql, location_id

need = {"read_products", "write_products", "read_inventory", "write_inventory",
        "read_orders", "write_orders", "read_draft_orders", "write_draft_orders", "read_locations"}
shop = _gql("{ shop{ name myshopifyDomain currencyCode } }")
print("Shop:", shop["data"]["shop"], f"({shop['_latency_ms']} ms)")
scopes = set(granted_scopes().split(","))
missing = sorted(need - scopes) if scopes != {"(static token)"} else []
print("Scopes OK" if not missing else f"Missing scopes: {', '.join(missing)}")
print("Location id:", location_id())
