"""Supplier integration: API-key protected demand briefs, and a signed webhook when a village order locks.

The webhook carries purchase-order lines only (supplier, items, quantities, prices). No household names or phones.
"""
import hashlib
import hmac
import json
import logging
import os
import threading

import httpx

from . import forecast

log = logging.getLogger("gaonmandi.supplier")
DEV_KEY = "dev-supplier-key"  # used only when SUPPLIER_API_KEY is not set at all; set a real key in production
_sent = set()


def api_key():
    return os.environ.get("SUPPLIER_API_KEY", DEV_KEY)


def key_ok(given):
    return bool(given) and hmac.compare_digest(given.encode(), api_key().encode())


def briefs(festival=True):
    return [{"sku": f["sku"], "item": f["names"]["en"], "unit": f["unit"], "supplier": f["supplier"],
             "district_next_month": f["district_next_month"], "guaranteed_price": f["guaranteed_price"],
             "supplier_revenue": f["supplier_revenue"], "text": forecast.supplier_brief_text(f["sku"], festival)}
            for f in forecast.build(festival)]


def sign(body: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def verify(body: bytes, secret: str, signature: str) -> bool:
    return hmac.compare_digest(sign(body, secret), signature or "")


def deliver(payload, url, secret, timeout=5.0):
    """POST the signed payload. Never raises: a down supplier must not break a village lock."""
    body = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    try:
        r = httpx.post(url, content=body, timeout=timeout,
                       headers={"Content-Type": "application/json", "X-GM-Signature": sign(body, secret)})
        if r.status_code >= 400:
            log.warning("supplier webhook got HTTP %s", r.status_code)
        return r.status_code
    except Exception as e:
        log.warning("supplier webhook failed: %s", type(e).__name__)
        return None


def notify_locked(receipts, wait=False):
    """Call after a cycle locks. Sends once per lock, in a background thread unless wait=True (tests)."""
    url = os.environ.get("SUPPLIER_WEBHOOK_URL", "")
    if not url or not receipts or receipts.get("locked_at") in _sent:
        return
    _sent.add(receipts["locked_at"])
    payload = {"event": "cycle.locked", "locked_at": receipts["locked_at"], "value": receipts["value"],
               "purchase_orders": [{"supplier": p["supplier"]["name"], "lines": p["lines"], "total": p["total"]}
                                   for p in receipts["purchase_orders"]]}
    secret = os.environ.get("SUPPLIER_WEBHOOK_SECRET", "")
    if wait:
        return deliver(payload, url, secret)
    threading.Thread(target=deliver, args=(payload, url, secret), daemon=True).start()
