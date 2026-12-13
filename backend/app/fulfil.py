"""Fulfilment of accepted open requests, one stage at a time.

ACCEPTED -> ORDERED (city shop bought it) -> PACKED (one shipment for everything ordered)
         -> AT_VILLAGE (village shop received the shipment) -> DELIVERED (handover with the villager's code).

Money moves only at handover: the villager pays their quote (deposit first) to the city shop, and the city shop
pays the village shop a commission on the product value. Nobody holds a pool.
"""
import functools
import secrets

from .payments import InsufficientFunds
from .store import now_iso

CITY, VILLAGE = "cityshop", "villageshop"
COMMISSION_PCT = 3
MAX_OTP_TRIES = 5
STAGES = ["ACCEPTED", "ORDERED", "PACKED", "AT_VILLAGE", "DELIVERED"]


def _locked(fn):
    @functools.wraps(fn)
    def wrapper(store, *a, **k):
        with store._mx:
            return fn(store, *a, **k)
    return wrapper


def _find(store, rid):
    return next((r for r in store.requests if r["id"] == rid), None)


def stamp(r, stage):
    r["status"] = stage
    r.setdefault("events", []).append({"stage": stage, "ts": now_iso()})


def public(r):
    """A request as other roles see it: the pickup code is shown to the villager only."""
    return {k: v for k, v in r.items() if k not in ("otp", "otp_tries")}


def _new_otp():
    return f"{secrets.randbelow(10000):04d}"


def commission_for(r):
    q = r["quote"]
    return max(1, round(COMMISSION_PCT / 100 * q["unit_price"] * r["qty"]))


@_locked
def mark_ordered(store, rid):
    r = _find(store, rid)
    if not r:
        return {"ok": False, "code": "NOT_FOUND", "reason": "No such request."}
    if r["status"] != "ACCEPTED":
        return {"ok": False, "code": "BAD_STATE", "reason": "Only an accepted request can be marked ordered."}
    stamp(r, "ORDERED")
    store._log("ORDERED", r["hh"], None, r["qty"], r["quote"]["unit_price"], f"{rid} ordered by the city shop")
    store.add_trace("Market", "fulfil", f"{rid} ordered by the city shop")
    return {"ok": True, "code": "ORDERED", "request": public(r)}


@_locked
def pack(store):
    """One shipment for everything ordered, so the village gets a single trip and a single delivery."""
    rows = [r for r in store.requests if r["status"] == "ORDERED"]
    if not rows:
        return {"ok": False, "code": "NOTHING_TO_PACK", "reason": "Mark items as ordered first."}
    store.shipment_seq = getattr(store, "shipment_seq", 0) + 1
    sid = f"SH-{store.shipment_seq:03d}"
    for r in rows:
        r["shipment"] = sid
        stamp(r, "PACKED")
    store._log("SHIPMENT", None, None, len(rows), None, f"{sid}: {len(rows)} parcels packed into one shipment")
    store.add_trace("Market", "fulfil", f"{sid} packed with {len(rows)} parcels: one trip to the village")
    return {"ok": True, "code": "PACKED", "shipment": sid, "parcels": len(rows)}


@_locked
def receive(store, sid):
    rows = [r for r in store.requests if r.get("shipment") == sid and r["status"] == "PACKED"]
    if not rows:
        return {"ok": False, "code": "NOT_FOUND", "reason": "No packed parcels in that shipment."}
    for r in rows:
        r["otp"], r["otp_tries"] = _new_otp(), 0
        stamp(r, "AT_VILLAGE")
    store._log("RECEIVED", None, None, len(rows), None, f"{sid} received at the village shop, {len(rows)} parcels")
    store.add_trace("Market", "fulfil", f"{sid} received at the village shop; pickup codes sent to {len(rows)} households")
    return {"ok": True, "code": "AT_VILLAGE", "parcels": len(rows)}


@_locked
def handover(store, rid, otp):
    r = _find(store, rid)
    if not r:
        return {"ok": False, "code": "NOT_FOUND", "reason": "No such parcel."}
    if r["status"] != "AT_VILLAGE":
        return {"ok": False, "code": "BAD_STATE", "reason": "This parcel is not waiting at the village shop."}
    if str(otp).strip() != r.get("otp"):
        r["otp_tries"] = r.get("otp_tries", 0) + 1
        if r["otp_tries"] >= MAX_OTP_TRIES:  # a guessed code never opens the parcel: issue a new one to the villager
            r["otp"], r["otp_tries"] = _new_otp(), 0
            return {"ok": False, "code": "OTP_RESET", "reason": "Too many wrong codes. A new code has been sent to the household."}
        return {"ok": False, "code": "BAD_OTP", "reason": "That code is not right."}
    q, hh = r["quote"], r["hh"]
    held = r.get("deposit", 0)
    comm = commission_for(r)
    try:
        store.pay.pay(hh, CITY, q["total"], min(held, q["total"]), f"{rid} paid at handover")
    except InsufficientFunds:
        return {"ok": False, "code": "INSUFFICIENT_FUNDS", "reason": f"The household needs Rs {q['total'] - held} in the wallet to take this parcel."}
    store.pay.pay(CITY, VILLAGE, comm, 0, f"{rid} village shop commission")
    r["deposit"], r["commission"] = 0, comm
    r.pop("otp", None), r.pop("otp_tries", None)
    stamp(r, "DELIVERED")
    store._log("DELIVERED", hh, None, r["qty"], q["unit_price"], f"{rid} handed over, Rs {q['total']} paid, Rs {comm} commission to the village shop")
    store.add_trace("Market", "fulfil", f"{rid} handed over to {r['who']}; paid Rs {q['total']}; village shop earns Rs {comm}")
    return {"ok": True, "code": "DELIVERED", "commission": comm, "request": public(r)}
