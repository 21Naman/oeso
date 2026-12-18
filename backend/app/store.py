"""In-memory market: commitments, the guardian's anti-manipulation rules, a hash-chained public ledger,
and a simulated payments ledger with refundable deposits.

One uniform clearing price per SKU per cycle: everyone pays the same tier price, so there is nothing to gain by
bargaining or bidding games. Each household commits only its own money; nothing is pooled.

Commitment states: INTEREST (free, does not move prices) -> ACTIVE (5% deposit held, counts) -> paid at lock.
"""
import hashlib
import json
import threading
import time
from datetime import datetime, timedelta, timezone

from . import anomaly, config
from .catalog import (HOUSEHOLDS, SEED_TARGETS, SHG_NAME, SHOPKEEPER, SKU_BY_ID, SKUS,
                      SUPPLIERS, make_rng, seed_commits)
from .payments import DEPOSIT_PCT, InsufficientFunds, PayLedger, deposit_for

QUARANTINE_AT = 60
CYCLE_SECONDS = 3 * 3600


def tier_price(sku, qty):
    price = sku["retail"]
    for mn, p in sku["tiers"]:
        if qty >= mn:
            price = p
    return price


def next_tier(sku, qty):
    for mn, p in sku["tiers"]:
        if qty < mn:
            return mn, p
    return None


def now_iso(offset_s=0):
    return (datetime.now(timezone.utc) + timedelta(seconds=offset_s)).strftime("%Y-%m-%dT%H:%M:%SZ")


class Store:
    def __init__(self, oil_walkthrough=False):
        self._mx = threading.RLock()
        self.oil_walkthrough = oil_walkthrough
        self.reset()

    # ------------------------------------------------------------------ lifecycle
    def reset(self):
        with self._mx:
            self.hh = {h["id"]: dict(h) for h in HOUSEHOLDS}
            self.commits = {}
            self.ledger = []
            self.alerts = []
            self.trace = []
            self.receipts = None
            self.pay = PayLedger()
            self.closes_at = time.time() + CYCLE_SECONDS
            self.trip = None
            self.requests = []
            self.oil_batch = None
            self.shipment_seq = 0
            self.cycle = {"id": "C-2026-51", "status": "OPEN", "village": "Hosahalli", "shg": SHG_NAME}
            self._seed()

    def _seed(self):
        rng = make_rng()
        for h in self.hh.values():
            self.pay.topup(h["id"], 20000 if h["type"] == "business" else 5000)
        self._log("CYCLE_OPEN", note="Cycle C-2026-51 opened. Tier prices published by suppliers.")
        for sku in SKUS:
            self._log("PRICE_PUBLISH", sku=sku["id"],
                      note="Tiers: " + ", ".join(f"{mn}+ units -> Rs {p}" for mn, p in sku["tiers"]))
        t = -3600 * 5
        for sku_id, target in SEED_TARGETS.items():
            sku = SKU_BY_ID[sku_id]
            for hid, qty in seed_commits(sku_id, target, rng).items():
                t += 37
                dep = deposit_for(sku["retail"], qty)
                self.pay.place_hold(hid, dep, f"{sku_id} deposit")
                self.commits[(hid, sku_id)] = {"qty": qty, "status": "ACTIVE", "flags": [], "score": 0,
                                               "ts": now_iso(t), "deposit": dep}
                self._log("COMMIT", hid, sku_id, qty, tier_price(sku, self.effective(sku_id)),
                          f"seeded neighbour commitment, deposit Rs {dep} held", ts=now_iso(t))

    # ------------------------------------------------------------------ ledger
    def _log(self, typ, hh=None, sku=None, qty=None, price=None, note="", ts=None):
        prev = self.ledger[-1]["hash"] if self.ledger else "GENESIS"
        entry = {"seq": len(self.ledger) + 1, "ts": ts or now_iso(), "type": typ, "hh": hh, "sku": sku,
                 "qty": qty, "price": price, "note": note, "prev": prev[:12]}
        body = json.dumps(entry, sort_keys=True, ensure_ascii=False)
        entry["hash"] = hashlib.sha256((prev + body).encode()).hexdigest()
        self.ledger.append(entry)
        return entry

    def verify_chain(self):
        prev = "GENESIS"
        for e in self.ledger:
            body = {k: v for k, v in e.items() if k != "hash"}
            digest = hashlib.sha256((prev + json.dumps(body, sort_keys=True, ensure_ascii=False)).encode()).hexdigest()
            if digest != e["hash"]:
                return {"ok": False, "broken_at": e["seq"], "entries": len(self.ledger)}
            prev = e["hash"]
        return {"ok": True, "entries": len(self.ledger), "head": prev[:16]}

    # ------------------------------------------------------------------ queries
    def effective(self, sku_id):
        return sum(c["qty"] for (h, s), c in self.commits.items() if s == sku_id and c["status"] == "ACTIVE")

    def quarantined(self, sku_id):
        return sum(c["qty"] for (h, s), c in self.commits.items() if s == sku_id and c["status"] == "QUARANTINED")

    def interest(self, sku_id):
        return sum(c["qty"] for (h, s), c in self.commits.items() if s == sku_id and c["status"] == "INTEREST")

    def sku_view(self, sku):
        qty = self.effective(sku["id"])
        price = tier_price(sku, qty)
        nxt = next_tier(sku, qty)
        prev_floor = 0
        for mn, _ in sku["tiers"]:
            if qty >= mn:
                prev_floor = mn
        progress = 1.0 if not nxt else (qty - prev_floor) / (nxt[0] - prev_floor)
        return {
            "id": sku["id"], "names": sku["names"], "unit": sku["unit"], "retail": sku["retail"],
            "ref_price": sku["ref_price"], "cap": sku["cap"], "tiers": sku["tiers"],
            "supplier": SUPPLIERS[sku["supplier"]]["name"],
            "qty": qty, "price": price, "saved_per_unit": sku["retail"] - price,
            "next_min": nxt[0] if nxt else None, "next_price": nxt[1] if nxt else None,
            "need": (nxt[0] - qty) if nxt else 0, "progress": round(progress, 3),
            "participants": len({h for (h, s), c in self.commits.items() if s == sku["id"] and c["status"] == "ACTIVE"}),
            "quarantined_qty": self.quarantined(sku["id"]), "interest_qty": self.interest(sku["id"]),
        }

    def my_summary(self, hh_id):
        with self._mx:
            return self._my_summary(hh_id)

    def _my_summary(self, hh_id):
        lines, saved, total, held = [], 0, 0, 0
        for (h, s), c in list(self.commits.items()):
            if h != hh_id or c["status"] == "CANCELLED":
                continue
            sku = SKU_BY_ID[s]
            price = tier_price(sku, self.effective(s))
            status = "REFUNDED" if c.get("refunded") else c["status"]
            lines.append({"sku": s, "qty": c["qty"], "status": status, "price": price, "retail": sku["retail"],
                          "names": sku["names"], "deposit": c.get("deposit", 0)})
            held += c.get("deposit", 0)
            if c["status"] == "ACTIVE" and not c.get("refunded"):
                saved += (sku["retail"] - price) * c["qty"]
                total += price * c["qty"]
        return {"lines": lines, "saved": saved, "total": total, "deposit_held": held, "wallet": self.pay.wallet(hh_id)}

    def remaining_s(self):
        return max(0, int(self.closes_at - time.time()))

    def snapshot(self, me="HH-01"):
        with self._mx:
            if self.cycle["status"] == "OPEN" and time.time() >= self.closes_at:
                self.lock(auto=True)
            return {
                "cycle": {**self.cycle, "oil_walkthrough": self.oil_walkthrough,
                          "remaining_s": self.remaining_s() if self.cycle["status"] == "OPEN" else 0,
                          "deposit_pct": DEPOSIT_PCT},
                "skus": [self.sku_view(s) for s in SKUS],
                "households": [{k: h[k] for k in ("id", "name", "name_kn", "type", "shg", "verified", "weeks", "device", "phone")}
                               for h in self.hh.values()],
                "me": {"id": me, "profile": self.hh[me], **self.my_summary(me),
                       "requests": [dict(r) for r in reversed(self.requests) if r["hh"] == me]},
                "requests": [{k: v for k, v in r.items() if k not in ("otp", "otp_tries")} for r in reversed(self.requests)],
                "ledger": self.ledger[-80:][::-1],
                "ledger_total": len(self.ledger),
                "alerts": self.alerts[::-1],
                "trace": self.trace[-40:][::-1],
                "receipts": self.receipts,
                "oil_batch": dict(self.oil_batch) if self.oil_batch else None,
                "shopkeeper": SHOPKEEPER,
                "village_savings": self._village_savings(),
                "demand": self._demand_signal(),
            }

    def _village_savings(self):
        saved = sum((SKU_BY_ID[s]["retail"] - tier_price(SKU_BY_ID[s], self.effective(s))) * c["qty"]
                    for (h, s), c in self.commits.items() if c["status"] == "ACTIVE" and not c.get("refunded"))
        homes = len({h for (h, s), c in self.commits.items() if c["status"] == "ACTIVE"})
        return {"saved": saved, "households": homes}

    def _demand_signal(self):
        committed = sum(self.effective(s["id"]) for s in SKUS)
        interest = sum(self.interest(s["id"]) for s in SKUS)
        return {"committed": committed, "interest": interest}

    # ------------------------------------------------------------------ guardian rules
    def _guardian(self, h, sku, qty, others):
        flags = []

        def add(code, label, pts):
            flags.append({"code": code, "label": label, "points": pts})

        dup = [o for o in self.hh.values() if o["id"] != h["id"] and o["device"] == h["device"]
               and any(k[0] == o["id"] and c["status"] != "CANCELLED" for k, c in self.commits.items())]
        if dup:
            add("DUP_DEVICE", f"Same phone/device as {len(dup)} other account(s)", 40)
        if not h["verified"]:
            add("UNVERIFIED", "Not verified by the SHG", 20)
        if h["weeks"] < 2:
            add("NEW_ACCOUNT", "Account is under 2 weeks old", 15)
        total = others + qty
        if total >= 20 and qty / total > 0.30:
            add("CONCENTRATION", f"One account holds {round(100 * qty / total)}% of this pool", 40)
        push = tier_price(sku, total) < tier_price(sku, others)
        if push:
            add("TIER_PUSH", "This order alone moves the whole village to a cheaper tier", 30)
        score = sum(f["points"] for f in flags)
        # learned second opinion (None when scikit-learn is missing: rules only)
        cap = sku["cap"] * (3 if h["type"] == "business" else 1)
        an = anomaly.score(anomaly.features(len(dup), h["weeks"], qty, cap, others, push))
        if anomaly.is_anomalous(an):
            add("ANOMALY", f"Order pattern is unusual for this village (anomaly score {an})", 0)
        return flags, score, an

    def _alert(self, severity, title, detail, hhs, sku_id):
        a = {"id": f"AL-{len(self.alerts) + 1:03d}", "ts": now_iso(), "severity": severity, "title": title,
             "detail": detail, "hhs": hhs, "sku": sku_id, "status": "OPEN"}
        self.alerts.append(a)
        return a

    # ------------------------------------------------------------------ actions
    def _release(self, hh_id, c, sku_id, why):
        dep = c.get("deposit", 0)
        if dep and c["status"] in ("ACTIVE", "QUARANTINED") and not c.get("refunded"):
            self.pay.release(hh_id, dep, f"{sku_id} deposit {why}")
        c["deposit"] = 0

    def commit(self, hh_id, sku_id, qty, source="app", deposit=True):
        with self._mx:
            if self.cycle["status"] == "OPEN" and time.time() >= self.closes_at:
                self.lock(auto=True)
            if self.cycle["status"] != "OPEN":
                return {"ok": False, "code": "LOCKED", "reason": "This cycle is already locked."}
            sku, h = SKU_BY_ID.get(sku_id), self.hh.get(hh_id)
            if not sku or not h:
                return {"ok": False, "code": "UNKNOWN", "reason": "Unknown item or household."}
            qty = int(qty)
            key = (hh_id, sku_id)
            prev = self.commits.get(key)
            before_qty = self.effective(sku_id)
            before_price = tier_price(sku, before_qty)
            if qty <= 0:
                if prev and prev["status"] != "CANCELLED":
                    self._release(hh_id, prev, sku_id, "released on cancel")
                    prev["status"] = "CANCELLED"
                    self._log("CANCEL", hh_id, sku_id, 0, None, "cancelled before lock, deposit released")
                return {"ok": True, "code": "CANCELLED", "price": tier_price(sku, self.effective(sku_id))}
            cap = sku["cap"] * (3 if h["type"] == "business" else 1)
            if qty > cap:
                self._log("REJECT", hh_id, sku_id, qty, None, f"over fair-share cap of {cap}")
                return {"ok": False, "code": "OVER_CAP",
                        "reason": f"Fair-share cap is {cap} per household for this item, so one buyer cannot corner the pool."}
            if not deposit:  # interest only: recorded, but never counted toward a tier
                if prev:
                    self._release(hh_id, prev, sku_id, "released (moved to interest)")
                self.commits[key] = {"qty": qty, "status": "INTEREST", "flags": [], "score": 0, "ts": now_iso(), "deposit": 0}
                self._log("INTEREST", hh_id, sku_id, qty, None, "interest registered, no deposit: not counted toward price")
                nxt = next_tier(sku, before_qty)
                return {"ok": True, "code": "INTEREST", "events": [], "price": before_price, "qty": before_qty,
                        "next_min": nxt[0] if nxt else None, "next_price": nxt[1] if nxt else None,
                        "need": (nxt[0] - before_qty) if nxt else 0, "deposit": 0}
            dep = deposit_for(sku["retail"], qty)
            returnable = prev.get("deposit", 0) if prev and prev["status"] in ("ACTIVE", "QUARANTINED") else 0
            if dep > self.pay.available(hh_id) + returnable:
                return {"ok": False, "code": "INSUFFICIENT_FUNDS",
                        "reason": f"Deposit of Rs {dep} needs a wallet top-up (available Rs {self.pay.available(hh_id)})."}
            if prev:
                self._release(hh_id, prev, sku_id, "replaced")
            self.pay.place_hold(hh_id, dep, f"{sku_id} deposit")
            others = before_qty - (prev["qty"] if prev and prev["status"] == "ACTIVE" else 0)
            flags, score, an = self._guardian(h, sku, qty, others)
            # hybrid: a rule hit OR a high anomaly score holds the demand out of the price
            status = "QUARANTINED" if score >= QUARANTINE_AT or anomaly.is_anomalous(an) else "ACTIVE"
            self.commits[key] = {"qty": qty, "status": status, "flags": flags, "score": score, "anomaly": an,
                                 "ts": now_iso(), "deposit": dep}
            events = []
            if status == "QUARANTINED":
                ring = [o["id"] for o in self.hh.values() if o["device"] == h["device"]]
                for (oh, os_), oc in self.commits.items():
                    if oh in ring and os_ == sku_id and oc["status"] == "ACTIVE":
                        oc["status"] = "QUARANTINED"
                self._log("FLAG", hh_id, sku_id, qty, None,
                          f"quarantined (risk {score}, anomaly {an}): " + "; ".join(f["label"] for f in flags))
                existing = next((a for a in self.alerts if a["status"] == "OPEN" and a["sku"] == sku_id
                                 and set(a["hhs"]) & set(ring)), None)
                if existing:
                    existing["hhs"] = sorted(set(existing["hhs"]) | set(ring))
                    existing["detail"] = self._ring_text(existing["hhs"], sku_id)
                    alert = existing
                else:
                    alert = self._alert("high", "Possible fake-demand ring", self._ring_text(ring, sku_id), ring, sku_id)
                alert.setdefault("scores", {})[hh_id] = {"risk": score, "anomaly": an}
                alert["anomaly"] = max(v["anomaly"] or 0 for v in alert["scores"].values()) if an is not None else None
                events.append("quarantined")
            else:
                self._log("COMMIT" if not prev else "UPDATE", hh_id, sku_id, qty, tier_price(sku, self.effective(sku_id)),
                          f"via {source}, deposit Rs {dep} held")
            after_qty = self.effective(sku_id)
            after_price = tier_price(sku, after_qty)
            if after_price < before_price:
                events.append("tier_crossed")
                self._log("TIER_REACHED", None, sku_id, after_qty, after_price,
                          f"{sku['names']['en']} reached {after_qty} units: everyone now pays Rs {after_price}")
            nxt = next_tier(sku, after_qty)
            return {"ok": True, "code": status, "events": events, "price": after_price,
                    "price_before": before_price, "qty": after_qty, "flags": flags, "score": score, "anomaly": an, "deposit": dep,
                    "next_min": nxt[0] if nxt else None, "next_price": nxt[1] if nxt else None,
                    "need": (nxt[0] - after_qty) if nxt else 0}

    def _ring_text(self, ids, sku_id):
        units = sum(c["qty"] for (h, s), c in self.commits.items() if h in ids and s == sku_id)
        return (f"{len(ids)} accounts share one device and ordered {units} units of {SKU_BY_ID[sku_id]['names']['en']} "
                f"within seconds, enough to move the village to a cheaper tier on their own. Their units are held out "
                f"of the tier count until the SHG verifies them. Honest buyers' price is unaffected.")

    def resolve_alert(self, alert_id, approve):
        with self._mx:
            a = next((x for x in self.alerts if x["id"] == alert_id), None)
            if not a or a["status"] != "OPEN" or self.cycle["status"] != "OPEN":
                return {"ok": False}
            for hid in a["hhs"]:
                c = self.commits.get((hid, a["sku"]))
                if not c or c["status"] != "QUARANTINED":
                    continue
                if approve:
                    self.hh[hid]["verified"] = True
                    c["status"] = "ACTIVE"
                else:
                    self._release(hid, c, a["sku"], "released: account rejected")
                    c["status"] = "CANCELLED"
                self._log("VERIFY" if approve else "REJECT", hid, a["sku"], c["qty"], None,
                          "SHG leader " + ("verified the account" if approve else "rejected the account, deposit released"))
            a["status"] = "VERIFIED" if approve else "REJECTED"
            return {"ok": True}

    def lock(self, auto=False):
        with self._mx:
            if self.cycle["status"] != "OPEN":
                return self.receipts
            from . import fulfil

            per_hh, pos, refunded, applied = {}, {}, [], 0
            route_oil = False
            for sku in SKUS:
                sid = sku["id"]
                mine = [(h, c) for (h, s), c in self.commits.items() if s == sid]
                while True:  # drop households that cannot pay, then re-price: a forfeit may change the tier
                    qty = self.effective(sid)
                    price = tier_price(sku, qty)
                    broke = [(h, c) for h, c in mine if c["status"] == "ACTIVE" and not c.get("paid") and price < sku["retail"]
                             and c["qty"] * price - min(c.get("deposit", 0), c["qty"] * price) > self.pay.available(h)]
                    if not broke:
                        break
                    for h, c in broke:
                        self.pay.forfeit(h, sku["supplier"], c.get("deposit", 0), f"{sid}: could not pay at lock, deposit forfeited")
                        self._log("FORFEIT", h, sid, c["qty"], None, "could not pay at lock: deposit forfeited to supplier")
                        c["status"], c["deposit"] = "CANCELLED", 0
                if qty == 0 or price == sku["retail"]:
                    # first tier not reached: no order is placed and every deposit goes back
                    for h, c in mine:
                        if c["status"] in ("ACTIVE", "QUARANTINED") and c.get("deposit") and not c.get("refunded"):
                            refunded.append({"hh": h, "name": self.hh[h]["name"], "sku": sid, "amount": c["deposit"]})
                            self._release(h, c, sid, "refunded: tier not reached")
                            c["refunded"] = True
                    if qty:
                        self._log("NO_TIER", None, sid, qty, None, "first tier not reached: deposits refunded, no order placed")
                    continue
                self._log("LOCK", None, sid, qty, price, f"clearing price Rs {price} for all {qty} units")
                po = pos.setdefault(sku["supplier"], {"supplier": SUPPLIERS[sku["supplier"]], "lines": [], "total": 0})
                oil_walkthrough_line = self.oil_walkthrough and sid == "oil" and qty == 40 and price == 136
                route_oil = route_oil or oil_walkthrough_line
                payee = fulfil.CITY if oil_walkthrough_line else sku["supplier"]
                paid_qty = 0
                for h, c in mine:
                    if c["status"] == "QUARANTINED":
                        self._release(h, c, sid, "released: held units never charged")
                    elif c["status"] == "ACTIVE" and not c.get("paid"):
                        amount = c["qty"] * price
                        from_hold = min(c.get("deposit", 0), amount)
                        try:
                            self.pay.pay(h, payee, amount, from_hold, f"{sid} x{c['qty']} @ Rs {price}")
                        except InsufficientFunds:
                            self.pay.forfeit(h, sku["supplier"], c.get("deposit", 0), f"{sid}: could not pay at lock, deposit forfeited")
                            c["status"], c["deposit"] = "CANCELLED", 0
                            self._log("FORFEIT", h, sid, c["qty"], None, "could not pay at lock: deposit forfeited to supplier")
                            continue
                        c["paid"], c["deposit"], applied = True, 0, applied + from_hold
                        paid_qty += c["qty"]
                        r = per_hh.setdefault(h, {"hh": h, "name": self.hh[h]["name"], "lines": [], "total": 0, "saved": 0, "deposit": 0})
                        r["lines"].append({"sku": sid, "name": sku["names"]["en"], "qty": c["qty"], "price": price})
                        r["total"] += amount
                        r["deposit"] += from_hold
                        r["saved"] += c["qty"] * (sku["retail"] - price)
                supplier_price = fulfil.OIL_WHOLESALE_PRICE if oil_walkthrough_line else price
                line = {"sku": sid, "name": sku["names"]["en"], "qty": paid_qty, "price": price}
                if self.oil_walkthrough:
                    line["supplier_price"] = supplier_price
                    po["supplier_total"] = po.get("supplier_total", 0) + paid_qty * supplier_price
                po["lines"].append(line)
                po["total"] += paid_qty * price
            value = sum(p["total"] for p in pos.values())
            self.receipts = {
                "locked_at": now_iso(), "households": sorted(per_hh.values(), key=lambda r: r["hh"]),
                "purchase_orders": list(pos.values()), "value": value, "refunded": refunded,
                "deposits_applied": applied, "village_saved": sum(r["saved"] for r in per_hh.values()),
                "shopkeeper_commission": round(value * SHOPKEEPER["commission_pct"] / 100),
                "auto": auto,
            }
            self.cycle["status"] = "LOCKED"
            if route_oil:
                fulfil.create_oil_batch(self, per_hh.values())
            self._log("CYCLE_LOCK", note=f"{'Auto-locked at the deadline' if auto else 'Locked'}. Rs {value} of orders, each household charged only its own total.")
            return self.receipts

    def shorten_cycle(self, seconds=20):
        with self._mx:
            self.closes_at = time.time() + seconds
            return {"remaining_s": seconds}

    # ------------------------------------------------------------------ demo simulations
    def oil_neighbours(self, buyer):
        with self._mx:
            order = self.commits.get((buyer, "oil"), {})
            if not self.oil_walkthrough or self.cycle["status"] != "OPEN" or self.remaining_s() == 0:
                return {"ok": False, "code": "BAD_STATE", "reason": "Start with an open oil walkthrough."}
            if self.effective("oil") != 35 or order.get("qty") != 1 or order.get("status") != "ACTIVE":
                return {"ok": False, "code": "BAD_STATE", "reason": "First confirm one oil pack with your deposit, bringing the pool to 35."}
            sku = SKU_BY_ID["oil"]
            neighbours = []
            for h in self.hh.values():
                hid = h["id"]
                if hid == buyer or not h["verified"] or (hid, "oil") in self.commits:
                    continue
                if self.pay.available(hid) < deposit_for(sku["retail"], 1):
                    continue
                _, risk, ml = self._guardian(h, sku, 1, 35 + len(neighbours))
                if risk < QUARANTINE_AT and not anomaly.is_anomalous(ml):
                    neighbours.append(hid)
                if len(neighbours) == 5:
                    break
            if len(neighbours) != 5:
                return {"ok": False, "code": "BAD_STATE", "reason": "Five eligible demo neighbours are unavailable. Reset the walkthrough and retry."}
            for hid in neighbours:
                self.commit(hid, "oil", 1, source="demo neighbour")
            return {"ok": True, "qty": self.effective("oil"), "price": tier_price(sku, self.effective("oil"))}

    def crowd_step(self):
        """The village 'wakes up': a few verified neighbours add orders, pushing pools toward their next tier."""
        with self._mx:
            rng = make_rng()
            rng.seed(time.time_ns())
            events = []
            order = ["oil", "oil", "dal", "rice", "detergent"]
            for _ in range(3):
                sku = SKU_BY_ID[rng.choice(order)]
                pool = [h for h in self.hh.values() if h["verified"] and h["id"] != "HH-01" and not h["id"].startswith("FAKE")]
                rng.shuffle(pool)
                for h in pool:
                    cap = sku["cap"] * (3 if h["type"] == "business" else 1)
                    have = self.commits.get((h["id"], sku["id"]), {"qty": 0, "status": "NONE"})
                    if have["status"] == "ACTIVE" and have["qty"] >= cap:
                        continue
                    new = min(cap, (have["qty"] if have["status"] == "ACTIVE" else 0) + rng.choice([1, 2]))
                    r = self.commit(h["id"], sku["id"], new, source="neighbour")
                    if not r.get("ok"):
                        continue
                    events.append({"hh": h["name"], "sku": sku["id"], "qty": new, **{k: r.get(k) for k in ("price", "price_before", "events")}})
                    break
            return events

    def attack_step(self, i):
        """A fake ring: many 'households' on a single phone each order within the per-household cap. Each still pays a deposit."""
        with self._mx:
            hid = f"FAKE-{i + 1:02d}"
            if hid not in self.hh:
                self.hh[hid] = {"id": hid, "name": f"New account {i + 1}", "name_kn": None, "type": "household", "shg": False,
                                "verified": False, "weeks": 0, "device": "DEV-X9", "phone": f"+91 70•••{i + 10:02d}0"}
                self.pay.topup(hid, 500)
            r = self.commit(hid, "oil", 5, source="unknown")
            return {"hh": hid, **{k: r.get(k) for k in ("code", "price", "price_before", "events", "flags", "score", "anomaly", "deposit")}}

    def add_trace(self, agent, kind, text, ms=None, meta=None):
        with self._mx:
            self.trace.append({"id": len(self.trace) + 1, "ts": now_iso(), "agent": agent, "kind": kind, "text": text,
                               "ms": ms, "meta": meta or {}})


store = Store(oil_walkthrough=config.OIL_WALKTHROUGH)
