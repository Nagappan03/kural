"""Shopify Admin API auth for Kural.

Dev Dashboard apps (the only kind Shopify lets you create since Jan 2026) don't show a token.
The app trades its client ID and secret for a 24-hour token (client credentials grant),
so we fetch one and refresh it a few minutes before it expires.
Docs: shopify.dev/docs/apps/build/authentication-authorization/client-credentials-grant
"""
import os, time, threading, requests

_lock = threading.Lock()
_cache = {"token": None, "expires_at": 0.0}

def shop_domain() -> str:
    s = os.environ["SHOPIFY_STORE"].strip().lower()
    s = s.removeprefix("https://").removeprefix("http://").rstrip("/")
    return s if s.endswith(".myshopify.com") else f"{s}.myshopify.com"

def get_token() -> str:
    static = os.environ.get("SHOPIFY_ADMIN_TOKEN")
    if static:  # an older-style custom app token, if one exists
        return static
    with _lock:
        if _cache["token"] and time.time() < _cache["expires_at"] - 300:
            return _cache["token"]
        r = requests.post(f"https://{shop_domain()}/admin/oauth/access_token",
                          data={"grant_type": "client_credentials",
                                "client_id": os.environ["SHOPIFY_CLIENT_ID"],
                                "client_secret": os.environ["SHOPIFY_CLIENT_SECRET"]},
                          headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=20)
        if r.status_code != 200:
            raise RuntimeError(f"Shopify token request failed ({r.status_code}): {r.text[:300]}")
        body = r.json()
        _cache["token"] = body["access_token"]
        _cache["expires_at"] = time.time() + int(body.get("expires_in", 86399))
        _cache["scope"] = body.get("scope", "")
        return _cache["token"]

def granted_scopes() -> str:
    get_token()
    return _cache.get("scope", "(static token)")
