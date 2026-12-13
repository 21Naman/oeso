"""Online sellers lane: pool many families' online wishes into one cart per seller so delivery fees are shared.

Honest scope: there is no free, legal price feed for Amazon or Flipkart. Amazon's official API is for approved
affiliates and Flipkart offers none we can use, and scraping breaks their terms. So prices come from a pluggable
source, in priority order: (1) a price the hub operator checked by hand, (2) an official API when one is configured,
(3) a seeded demo catalogue, clearly labelled illustrative. The hub operator places the real order by hand.
"""
import os

import functools


def _locked(fn):
    @functools.wraps(fn)
    def wrapper(store, *a, **k):
        with store._mx:
            return fn(store, *a, **k)
    return wrapper


ITEMS = [
    {"id": "protein", "name": "Whey protein, 1 kg", "seller": "Amazon.in (demo)", "price": 1899, "mrp": 2499, "kg": 1.2},
    {"id": "patch", "name": "Acne patches, 36", "seller": "Flipkart (demo)", "price": 199, "mrp": 299, "kg": 0.05},
    {"id": "bottle", "name": "Steel water bottle, 1 L", "seller": "Amazon.in (demo)", "price": 349, "mrp": 599, "kg": 0.4},
    {"id": "charger", "name": "20 W phone charger", "seller": "Amazon.in (demo)", "price": 599, "mrp": 999, "kg": 0.15},
    {"id": "notebooks", "name": "School notebooks, pack of 12", "seller": "Flipkart (demo)", "price": 420, "mrp": 540, "kg": 2.1},
    {"id": "seeds", "name": "Vegetable seed kit", "seller": "Brand site (demo)", "price": 249, "mrp": 320, "kg": 0.2},
]
ITEM_BY_ID = {i["id"]: i for i in ITEMS}
# Delivery rules are illustrative; confirm each seller's current free-delivery threshold before relying on them.
SELLERS = {
    "Amazon.in (demo)": {"free_over": 499, "fee": 40},
    "Flipkart (demo)": {"free_over": 500, "fee": 40},
    "Brand site (demo)": {"free_over": 399, "fee": 49},
}
OFFICIAL_API_CONFIGURED = bool(os.getenv("OFFICIAL_PRICE_API_KEY"))  # hook for Amazon Creators API / affiliate feeds


def resolve_price(store, item_id):
    item = ITEM_BY_ID[item_id]
    if item_id in store.online_prices:
        return {"price": store.online_prices[item_id], "source": "hub operator, checked by hand"}
    if OFFICIAL_API_CONFIGURED:  # not wired: needs affiliate eligibility, see module docstring
        pass
    return {"price": item["price"], "source": "demo catalogue (illustrative)"}


def seed(store):
    """Four neighbours start each seller just below its free-delivery line, so the demo can tip one over live."""
    for hh, item in (("HH-02", "patch"), ("HH-03", "patch"), ("HH-04", "bottle"), ("HH-05", "seeds")):
        store.online[hh] = {item: 1}


@_locked
def add(store, hh, item_id, qty):
    if item_id not in ITEM_BY_ID:
        return {"ok": False}
    cart = store.online.setdefault(hh, {})
    if qty <= 0:
        cart.pop(item_id, None)
    else:
        cart[item_id] = min(int(qty), 5)
    return {"ok": True}


@_locked
def set_operator_price(store, item_id, price):
    if item_id not in ITEM_BY_ID or price <= 0:
        return {"ok": False}
    store.online_prices[item_id] = int(price)
    return {"ok": True}


def weights(store):
    out = {}
    for hh, cart in store.online.items():
        out[hh] = sum(ITEM_BY_ID[i]["kg"] * q for i, q in cart.items())
    return out


@_locked
def cart_view(store, me="HH-01"):
    sellers = []
    for seller, rule in SELLERS.items():
        lines, homes, subtotal, solo_fees = {}, set(), 0, 0
        for hh, cart in store.online.items():
            mine = {i: q for i, q in cart.items() if ITEM_BY_ID[i]["seller"] == seller}
            if not mine:
                continue
            hh_total = 0
            for i, q in mine.items():
                p = resolve_price(store, i)
                row = lines.setdefault(i, {"id": i, "name": ITEM_BY_ID[i]["name"], "qty": 0, "homes": 0, **p, "mrp": ITEM_BY_ID[i]["mrp"]})
                row["qty"] += q
                row["homes"] += 1
                hh_total += p["price"] * q
            subtotal += hh_total
            homes.add(hh)
            if hh_total < rule["free_over"]:
                solo_fees += rule["fee"]
        pooled_fee = 0 if subtotal >= rule["free_over"] else (rule["fee"] if subtotal else 0)
        sellers.append({"seller": seller, "lines": list(lines.values()), "homes": len(homes), "subtotal": subtotal,
                        "free_over": rule["free_over"], "remaining": max(0, rule["free_over"] - subtotal),
                        "fee": rule["fee"], "pooled_fee": pooled_fee, "solo_fees": solo_fees,
                        "fees_saved": solo_fees - pooled_fee, "progress": min(1, subtotal / rule["free_over"])})
    catalogue = [{**i, **resolve_price(store, i["id"]), "mine": store.online.get(me, {}).get(i["id"], 0)} for i in ITEMS]
    return {"sellers": sellers, "catalogue": catalogue, "fees_saved": sum(s["fees_saved"] for s in sellers),
            "homes": len([h for h, c in store.online.items() if c]),
            "official_api": OFFICIAL_API_CONFIGURED}
