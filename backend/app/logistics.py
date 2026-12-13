"""City hub and carry-back: pooled parcels travel from a Bengaluru hub to the village with a verified neighbour who
is making the trip anyway. Fuel is split by parcel weight, the carrier pays a share for their own load, and the
handover is confirmed by OTP and written to the public ledger.

Honest scope: costs and trips are simulated. Real operation needs a hub partner, carrier verification by the SHG,
and clear liability for lost or damaged parcels; keep to small consumer parcels.
"""
import hashlib
import secrets

from . import online
from .catalog import SKU_BY_ID

import functools


def _locked(fn):
    @functools.wraps(fn)
    def wrapper(store, *a, **k):
        with store._mx:
            return fn(store, *a, **k)
    return wrapper


HUB = {"name": "Namma City Hub (demo partner)", "city": "Bengaluru", "area": "Yeshwanthpur"}
DISTANCE_KM = 110
SOLO_TRIP_COST = 180   # bus fare, round trip, per household (assumption)
SOLO_HOURS = 6         # a day's work lost per solo trip (assumption)
HANDLING_PER_KG = 1.5
SKU_KG = {"rice": 5, "dal": 1, "oil": 1, "detergent": 1, "compost": 5, "bulb": 0.1}
TRAVELLERS = [
    {"id": "T1", "name": "Ramesh", "vehicle": "Mini van", "capacity_kg": 150, "rate_per_km": 9, "own_kg": 25, "day": "Saturday", "rating": 4.8, "trips": 14},
    {"id": "T2", "name": "Basavaraj", "vehicle": "Pickup truck", "capacity_kg": 400, "rate_per_km": 12, "own_kg": 60, "day": "Saturday", "rating": 4.6, "trips": 9},
    {"id": "T3", "name": "Meena", "vehicle": "Car", "capacity_kg": 60, "rate_per_km": 7, "own_kg": 10, "day": "Sunday", "rating": 4.9, "trips": 21},
]
STEPS = ["Planned", "Picked up at hub", "On the road", "Handed over in village"]


def parcels(store):
    per = {}
    if store.receipts:
        for r in store.receipts["households"]:
            per[r["hh"]] = per.get(r["hh"], 0) + sum(SKU_KG.get(l["sku"], 1) * l["qty"] for l in r["lines"])
        source = "locked orders"
    else:
        for (h, s), c in store.commits.items():
            if c["status"] == "ACTIVE" and not c.get("refunded"):
                per[h] = per.get(h, 0) + SKU_KG.get(s, 1) * c["qty"]
        source = "projected from committed orders"
    for h, kg in online.weights(store).items():
        per[h] = per.get(h, 0) + kg
    return {h: round(kg, 2) for h, kg in per.items() if kg > 0}, source


_SALT = secrets.token_hex(8)  # per-process, so OTPs are not computable from public ids


def _otp(traveller, step):
    return str(int(hashlib.sha256(f"{_SALT}-{traveller}-{step}".encode()).hexdigest(), 16) % 9000 + 1000)


@_locked
def plan(store, traveller_id=None):
    per, source = parcels(store)
    total = round(sum(per.values()), 2)
    n = len(per)
    cands = []
    for t in TRAVELLERS:
        fuel = 2 * DISTANCE_KM * t["rate_per_km"]
        load = total + t["own_kg"]
        feasible = load <= t["capacity_kg"]
        collective = fuel * total / load + HANDLING_PER_KG * total
        cands.append({**t, "feasible": feasible, "fuel": fuel, "collective_cost": round(collective), "carrier_share": round(fuel * t["own_kg"] / load),
                      "per_kg": round(collective / total, 2) if total else 0})
    ok = [c for c in cands if c["feasible"]]
    best = min(ok, key=lambda c: c["collective_cost"]) if ok else None
    chosen_id = traveller_id or (store.trip["traveller"] if store.trip else (best["id"] if best else None))
    chosen = next((c for c in cands if c["id"] == chosen_id), best)
    if chosen and not chosen["feasible"]:
        chosen = best  # never plan a trip the vehicle cannot carry
    rows = []
    if chosen and total:
        load = total + chosen["own_kg"]
        for h, kg in sorted(per.items(), key=lambda x: -x[1]):
            share = chosen["fuel"] * kg / load + HANDLING_PER_KG * kg
            rows.append({"hh": h, "name": store.hh[h]["name"], "kg": kg, "share": round(share, 1)})
    baseline = n * SOLO_TRIP_COST
    collective = chosen["collective_cost"] if chosen else 0
    step = store.trip["step"] if store.trip else -1
    return {
        "hub": HUB, "distance_km": DISTANCE_KM, "source": source, "total_kg": total, "households": n,
        "parcels": rows, "candidates": cands, "recommended": best["id"] if best else None,
        "chosen": chosen["id"] if chosen else None, "chosen_detail": chosen,
        "baseline_cost": baseline, "collective_cost": collective, "saved": max(0, baseline - collective),
        "hours_saved": n * SOLO_HOURS, "avg_share": round(collective / n, 1) if n else 0,
        "steps": [{"label": s, "done": i <= step} for i, s in enumerate(STEPS)], "step": step,
        "otp": _otp(chosen["id"], step + 1) if chosen and 0 <= step < len(STEPS) - 1 else None,
        "assumptions": f"Bus fare Rs {SOLO_TRIP_COST} and {SOLO_HOURS} h per solo trip; hub handling Rs {HANDLING_PER_KG}/kg.",
    }


@_locked
def assign(store, traveller_id):
    cand = next((c for c in plan(store)["candidates"] if c["id"] == traveller_id), None)
    if not cand or not cand["feasible"]:
        return {"ok": False, "reason": "That vehicle cannot carry this load."}
    store.trip = {"traveller": traveller_id, "step": 0}
    t = next(t for t in TRAVELLERS if t["id"] == traveller_id)
    store._log("LOGISTICS", note=f"Trip planned: {t['name']} ({t['vehicle']}) carries parcels from {HUB['name']} on {t['day']}")
    store.add_trace("Logistics", "plan", f"{t['name']}'s {t['vehicle'].lower()} chosen: lowest shared cost for {plan(store)['total_kg']} kg")
    return {"ok": True}


@_locked
def advance(store):
    if not store.trip or store.trip["step"] >= len(STEPS) - 1:
        return {"ok": False}
    store.trip["step"] += 1
    s = store.trip["step"]
    t = next(t for t in TRAVELLERS if t["id"] == store.trip["traveller"])
    note = {1: f"Parcels collected at {HUB['name']}; OTP confirmed", 2: f"{t['name']} left Bengaluru with the group's parcels",
            3: "Handed over at the village shop; each household confirmed with its OTP"}[s]
    store._log("LOGISTICS", note=note)
    store.add_trace("Logistics", "step", note)
    return {"ok": True}
