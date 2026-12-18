"""Open requests: anything a villager asks for that is not one of the pooled staples.

The city shopkeeper quotes these later; until then nothing is charged and no deposit is held.
"""
import functools

from .store import now_iso

MAX_NAME = 80
MAX_QTY = 20
BISCUIT_DEMO = "biscuit"


def _locked(fn):
    @functools.wraps(fn)
    def wrapper(store, *a, **k):
        with store._mx:
            return fn(store, *a, **k)
    return wrapper


@_locked
def create(store, hh, name_dict, qty, notes, lang, source, *, demo=None):
    name_en = " ".join(str((name_dict or {}).get("en") or "").split())[:MAX_NAME]
    if not name_en or hh not in store.hh:
        return {"ok": False, "code": "EMPTY_NAME", "reason": "Please say which item you need."}
    name = {k: " ".join(str((name_dict or {}).get(k) or name_en).split())[:MAX_NAME] or name_en for k in ("en", "kn", "hi")}
    name["en"] = name_en
    try:
        qty = int(qty)
    except (TypeError, ValueError):
        qty = 1
    qty = max(1, min(MAX_QTY, qty))
    who = store.hh[hh]["name"]
    same = next((r for r in store.requests if r["hh"] == hh and r["status"] == "NEW"
                 and r["name"]["en"].lower() == name_en.lower() and r.get("demo") == demo), None)
    if same:  # a retry or double tap updates the same request instead of creating another
        same["qty"] = qty
        return {"ok": True, "code": "REQUESTED", "request_id": same["id"], "request": same, "duplicate": True}
    req = {"id": f"RQ-{len(store.requests) + 1:03d}", "hh": hh, "who": who, "name": name, "qty": qty,
           "notes": str(notes or "")[:200], "lang": lang, "source": source if source in ("voice", "text") else "text",
           "status": "NEW", "ts": now_iso()}
    if demo is not None:
        req["demo"] = demo
    store.requests.append(req)
    store._log("REQUEST", hh, None, qty, None, f"{who} asked for {qty} x {name_en}: price on request")
    store.add_trace("Intake", "request", f"{req['id']}: {who} asked for {qty}× {name_en} (price on request)")
    return {"ok": True, "code": "REQUESTED", "request_id": req["id"], "request": req}


@_locked
def start_biscuit_demo(store, hh):
    existing = next((r for r in store.requests if r["hh"] == hh and r.get("demo") == BISCUIT_DEMO), None)
    if existing:
        return {"request_id": existing["id"]}

    name = {"en": "Krack Jack biscuits", "kn": "ಕ್ರ್ಯಾಕ್ ಜಾಕ್ ಬಿಸ್ಕತ್ತು", "hi": "क्रैक जैक बिस्कुट"}
    neighbours = [hid for hid in store.hh if hid != hh][:4]
    for hid, qty in zip(neighbours, (3, 6, 4, 7)):
        create(store, hid, name, qty, "Simulated neighbour request", "en", "text", demo=BISCUIT_DEMO)
    lead = create(store, hh, name, 5, "Follow this order through pickup", "en", "text", demo=BISCUIT_DEMO)
    return {"request_id": lead["request_id"]}


@_locked
def list_all(store):
    return [dict(r) for r in reversed(store.requests)]


@_locked
def list_for(store, hh):
    return [dict(r) for r in reversed(store.requests) if r["hh"] == hh]
