"""Seeds the dev store with a small Chennai textile catalogue for the Kural demo.
Run once: python -m scripts.seed_store. Safe to re-run: skips titles that already exist."""
from agent.shopify_tools import _gql, location_id

CATALOGUE = [  # title, price INR, stock
    ("Kanchipuram Silk Saree - Maroon", "8999.00", 12),
    ("Chettinad Cotton Saree - Mustard", "2499.00", 30),
    ("Cotton Veshti with Gold Border", "799.00", 60),
    ("Mysore Silk Saree - Peacock Blue", "6499.00", 8),
    ("Handloom Kurta - White", "1299.00", 40),
    ("Silk Pavadai for Girls - Green", "1899.00", 15),
    ("Madras Check Lungi", "449.00", 80),
    ("Kalamkari Dupatta", "999.00", 25),
]
SET = """mutation($input:ProductSetInput!){ productSet(synchronous:true, input:$input){
          product{ id title variants(first:1){ nodes{ id inventoryQuantity } } } userErrors{ field message } } }"""

loc = location_id()
for title, price, qty in CATALOGUE:
    found = _gql("query($q:String!){ products(first:1, query:$q){ nodes{ id } } }", {"q": f'title:"{title}"'})
    if found["data"]["products"]["nodes"]:
        print("exists:", title); continue
    d = _gql(SET, {"input": {
        "title": title, "status": "ACTIVE", "vendor": "Kural Demo Textiles", "tags": ["kural-demo"],
        "productOptions": [{"name": "Title", "values": [{"name": "Default Title"}]}],
        "variants": [{"optionValues": [{"optionName": "Title", "name": "Default Title"}], "price": price,
                      "inventoryItem": {"tracked": True},
                      "inventoryQuantities": [{"locationId": loc, "name": "available", "quantity": qty}]}]}})
    errs = (d.get("data") or {}).get("productSet", {}).get("userErrors") or d.get("errors")
    print("ERROR" if errs else "created:", title, errs or "")
