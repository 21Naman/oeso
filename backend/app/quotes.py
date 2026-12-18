"""Price discovery for open requests.

Two sources, never mixed up:
  - a quote: a price the city shopkeeper commits to. It is the only thing a villager is ever charged on.
  - an online reference: what the same item seems to cost online, read from web-search results. It is
    indicative, carries its source link, and is never charged or treated as a quote.
"""
import functools
import re
import statistics

from . import gnani
from .payments import InsufficientFunds, deposit_for
from .store import now_iso

MAX_UNIT = 200000
MAX_DELIVERY = 5000
_PRICE = re.compile(r"(?:₹|Rs\.?|INR)\s?(\d{1,3}(?:[ ,]\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)")


def _locked(fn):
    @functools.wraps(fn)
    def wrapper(store, *a, **k):
        with store._mx:
            return fn(store, *a, **k)
    return wrapper


def _find(store, rid):
    return next((r for r in store.requests if r["id"] == rid and not r.get("batch_id")), None)


def _amount(snippet):
    """First rupee amount in a snippet, or None. Search snippets list the selling price before the MRP."""
    m = _PRICE.search(snippet or "")
    if not m:
        return None
    try:
        v = float(re.sub(r"[ ,]", "", m.group(1)))
    except ValueError:
        return None
    return v if 1 <= v <= MAX_UNIT else None


def parse_sources(sources):
    out = []
    for s in sources or []:
        p = _amount(s.get("snippet", "") + " " + s.get("title", ""))
        if p:
            out.append({"title": str(s.get("title", ""))[:120], "url": str(s.get("url", "")), "price": round(p)})
    return out


@_locked
def quote(store, rid, unit_price, delivery=0, note=""):
    r = _find(store, rid)
    if not r:
        return {"ok": False, "code": "NOT_FOUND", "reason": "No such request."}
    if r["status"] not in ("NEW", "QUOTED", "ACCEPTED", "REPRICED"):
        return {"ok": False, "code": "CLOSED", "reason": "This request can no longer be re-quoted."}
    try:
        unit, dlv = int(unit_price), int(delivery or 0)
    except (TypeError, ValueError):
        return {"ok": False, "code": "BAD_PRICE", "reason": "Price must be a whole number of rupees."}
    if not 1 <= unit <= MAX_UNIT or not 0 <= dlv <= MAX_DELIVERY:
        return {"ok": False, "code": "BAD_PRICE", "reason": "That price is outside the allowed range."}
    q = {"unit_price": unit, "delivery": dlv, "total": unit * r["qty"] + dlv, "qty": r["qty"],
         "note": str(note or "")[:120], "source": "city shop quote", "ts": now_iso()}
    r.setdefault("quote_history", []).append(q)
    requote = r["status"] != "NEW"
    # a changed price after the villager said yes needs a fresh yes; the held deposit stays until they answer
    r["quote"], r["status"] = q, ("REPRICED" if r["status"] in ("ACCEPTED", "REPRICED") else "QUOTED")
    store._log("QUOTE", r["hh"], None, r["qty"], unit, f"{r['id']} quoted at Rs {unit} each + Rs {dlv} delivery")
    store.add_trace("Market", "quote", f"{r['id']} {'re-' if requote else ''}quoted by the city shop: {r['qty']} x Rs {unit} + Rs {dlv} delivery = Rs {q['total']}")
    return {"ok": True, "code": r["status"], "request": dict(r)}


def _mine(store, rid, hh):
    r = _find(store, rid)
    return r if r and r["hh"] == hh else None


@_locked
def accept(store, rid, hh):
    r = _mine(store, rid, hh)
    if not r:
        return {"ok": False, "code": "NOT_FOUND", "reason": "No such request."}
    if r["status"] not in ("QUOTED", "REPRICED"):
        return {"ok": False, "code": "NOT_QUOTED", "reason": "There is no price waiting for your answer."}
    q = r["quote"]
    new, held = deposit_for(q["unit_price"], r["qty"]), r.get("deposit", 0)
    try:
        if new > held:
            store.pay.place_hold(hh, new - held, f"{rid} deposit")
        elif new < held:
            store.pay.release(hh, held - new, f"{rid} deposit adjusted to the new price")
    except InsufficientFunds as e:
        return {"ok": False, "code": "INSUFFICIENT_FUNDS", "reason": str(e)}
    r["deposit"], r["accepted_quote"] = new, q
    if not any(e["stage"] == "ACCEPTED" for e in r.get("events", [])):
        r.setdefault("events", []).append({"stage": "ACCEPTED", "ts": now_iso()})
    r["status"] = "ACCEPTED"
    store._log("ACCEPT", hh, None, r["qty"], q["unit_price"], f"{rid} accepted at Rs {q['total']}, deposit Rs {new} held")
    store.add_trace("Market", "accept", f"{r['who']} accepted {rid} at Rs {q['total']}; deposit Rs {new} held in their own wallet")
    return {"ok": True, "code": "ACCEPTED", "request": dict(r)}


def _close(store, r, status, why):
    held = r.get("deposit", 0)
    if held:
        store.pay.release(r["hh"], held, f"{r['id']} deposit refunded: {why}")
        r["deposit"] = 0
    r["status"] = status
    return held


@_locked
def decline(store, rid, hh):
    r = _mine(store, rid, hh)
    if not r:
        return {"ok": False, "code": "NOT_FOUND", "reason": "No such request."}
    if r["status"] not in ("NEW", "QUOTED", "ACCEPTED", "REPRICED"):
        return {"ok": False, "code": "CLOSED", "reason": "This request is already closed."}
    refunded = _close(store, r, "DECLINED", "villager said no")
    store._log("DECLINE", hh, None, r["qty"], None, f"{rid} declined, Rs {refunded} refunded")
    store.add_trace("Market", "decline", f"{r['who']} declined {rid}; Rs {refunded} deposit refunded")
    return {"ok": True, "code": "DECLINED", "refunded": refunded, "request": dict(r)}


@_locked
def unavailable(store, rid):
    r = _find(store, rid)
    if not r:
        return {"ok": False, "code": "NOT_FOUND", "reason": "No such request."}
    if r["status"] not in ("NEW", "QUOTED", "ACCEPTED", "REPRICED", "ORDERED", "PACKED"):
        return {"ok": False, "code": "CLOSED", "reason": "This request is already closed."}
    refunded = _close(store, r, "UNAVAILABLE", "item not available")
    store._log("UNAVAILABLE", r["hh"], None, r["qty"], None, f"{rid} cannot be supplied, Rs {refunded} refunded")
    store.add_trace("Market", "unavailable", f"{rid} cannot be supplied; Rs {refunded} deposit refunded to {r['who']}")
    return {"ok": True, "code": "UNAVAILABLE", "refunded": refunded, "request": dict(r)}


def reference(store, rid):
    """Look up an indicative online price. Slow network call, so it runs outside the store lock."""
    with store._mx:
        r = _find(store, rid)
        if not r:
            return {"ok": False, "code": "NOT_FOUND", "reason": "No such request."}
        if r.get("reference"):
            return {"ok": True, "cached": True, "reference": r["reference"]}
        name = r["name"]["en"]
    if not gnani.llm_enabled():
        return {"ok": False, "code": "NO_REFERENCE", "reason": "Online lookup is not configured. Enter a quote by hand."}
    try:
        msg = gnani.chat([{"role": "user", "content": f"Current price in INR of: {name}. Search Indian online shops."}],
                         tools=[{"type": "web_search"}], max_tokens=200)
    except Exception:
        return {"ok": False, "code": "NO_REFERENCE", "reason": "Online lookup failed. Enter a quote by hand."}
    ws = msg.get("web_search") or {}
    found = parse_sources(ws.get("sources"))
    if not found:
        return {"ok": False, "code": "NO_REFERENCE", "reason": "No online price found. Enter a quote by hand.",
                "remaining_today": ws.get("remaining_today")}
    prices = [f["price"] for f in found]
    wide = max(prices) > 3 * min(prices)
    ref = {"price": round(statistics.median(prices)), "low": min(prices), "high": max(prices), "sources": found[:4],
           "confidence": "low" if wide else "indicative",
           "note": ("Wide range, mostly category pages: a rough guide only. " if wide else "Read from web search results. ")
                   + "Not a quote: nothing is charged on it.",
           "remaining_today": ws.get("remaining_today"), "ts": now_iso()}
    with store._mx:
        r = _find(store, rid)
        if r:
            r["reference"] = ref
            store.add_trace("Market", "reference", f"{rid} online reference about Rs {ref['price']} from {len(found)} source(s), indicative")
    return {"ok": True, "cached": False, "reference": ref}
