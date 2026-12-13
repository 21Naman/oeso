"""Simulated payments on an append-only, hash-chained ledger (the idea from the team's C blockchain project).

Balances are never stored by hand: they are replayed from the chain, so any edit to history is detectable.
No pooled wallet exists. A deposit is a HOLD on the household's OWN funds; at lock the hold is applied to that
household's own bill and paid straight to the supplier. Production would settle through UPI; this models the rules.

Honest scope: this is a tamper-evident ledger, not a public blockchain, and it moves no real money.
"""
import hashlib
import json
from datetime import datetime, timedelta, timezone

DEPOSIT_PCT = 5


def _ts(offset=0):
    return (datetime.now(timezone.utc) + timedelta(seconds=offset)).strftime("%Y-%m-%dT%H:%M:%SZ")


def deposit_for(retail_price, qty):
    """5% of the order at shop price. Conservative: the final tier price is lower, so the deposit never exceeds the bill."""
    return max(1, round(DEPOSIT_PCT / 100 * retail_price * qty))


class InsufficientFunds(Exception):
    pass


class PayLedger:
    def __init__(self):
        self.entries = []
        self.funds = {}
        self.hold = {}

    def _add(self, typ, acct, amount, ref="", to=None, from_hold=0):
        prev = self.entries[-1]["hash"] if self.entries else "GENESIS"
        e = {"seq": len(self.entries) + 1, "ts": _ts(), "type": typ, "acct": acct, "to": to, "amount": amount,
             "from_hold": from_hold, "ref": ref, "prev": prev[:12]}
        e["hash"] = hashlib.sha256((prev + json.dumps(e, sort_keys=True)).encode()).hexdigest()
        self.entries.append(e)
        self._apply(self.funds, self.hold, e)
        return e

    @staticmethod
    def _apply(funds, hold, e):
        a, amt, t = e["acct"], e["amount"], e["type"]
        if t == "TOPUP":
            funds[a] = funds.get(a, 0) + amt
        elif t == "HOLD":
            hold[a] = hold.get(a, 0) + amt
        elif t == "RELEASE":
            hold[a] = hold.get(a, 0) - amt
        elif t in ("PAY", "FORFEIT"):
            funds[a] = funds.get(a, 0) - amt
            funds[e["to"]] = funds.get(e["to"], 0) + amt
            hold[a] = hold.get(a, 0) - e["from_hold"]

    def available(self, acct):
        return self.funds.get(acct, 0) - self.hold.get(acct, 0)

    def topup(self, acct, amount, ref="UPI top-up (simulated)"):
        return self._add("TOPUP", acct, amount, ref)

    def place_hold(self, acct, amount, ref):
        if amount > self.available(acct):
            raise InsufficientFunds(f"Need Rs {amount}, only Rs {self.available(acct)} available")
        return self._add("HOLD", acct, amount, ref)

    def release(self, acct, amount, ref):
        if amount > 0:
            return self._add("RELEASE", acct, amount, ref)

    def pay(self, acct, to, amount, from_hold, ref):
        if amount - from_hold > self.available(acct):
            raise InsufficientFunds("balance too low at lock")
        return self._add("PAY", acct, amount, ref, to=to, from_hold=from_hold)

    def forfeit(self, acct, to, amount, ref):
        return self._add("FORFEIT", acct, amount, ref, to=to, from_hold=amount)

    def wallet(self, acct):
        return {"funds": self.funds.get(acct, 0), "hold": self.hold.get(acct, 0), "available": self.available(acct)}

    def verify(self):
        prev, funds, hold = "GENESIS", {}, {}
        for e in self.entries:
            body = {k: v for k, v in e.items() if k != "hash"}
            if hashlib.sha256((prev + json.dumps(body, sort_keys=True)).encode()).hexdigest() != e["hash"]:
                return {"ok": False, "broken_at": e["seq"], "entries": len(self.entries)}
            self._apply(funds, hold, e)
            prev = e["hash"]
        same = all(funds.get(k, 0) == v for k, v in self.funds.items()) and all(hold.get(k, 0) == v for k, v in self.hold.items())
        return {"ok": same, "entries": len(self.entries), "head": prev[:16], **({} if same else {"broken_at": 0})}
